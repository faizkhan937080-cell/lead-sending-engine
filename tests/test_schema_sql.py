import re
from pathlib import Path

import pytest
from pglast import ast, parse_sql

from tests.schema_contract import CONTRACT

SQL_PATH = Path(__file__).parent.parent / "db" / "migrations" / "001_init_schema.sql"
SQL = SQL_PATH.read_text(encoding="utf-8")
STMTS = [raw.stmt for raw in parse_sql(SQL)]
TABLES = {s.relation.relname: s for s in STMTS if isinstance(s, ast.CreateStmt)}
NO_TENANT = {"sync_checkpoints", "sync_dead_letter", "mx_domain_cache", "system_config",
             "seed_placement_logs"}
GLOBAL_SQL = "tenant_id = current_setting('app.current_tenant_id', true)"


def flat(text):
    return " ".join(text.split())


def table_sql(name):
    return re.search(rf"CREATE TABLE IF NOT EXISTS {name} \((.*?)\n\);", SQL, re.S).group(1)


def test_sql_parses_with_real_postgres_parser():
    assert len(STMTS) > 60


def test_exactly_18_tables_matching_the_brief():
    assert len(TABLES) == 18
    assert set(TABLES) == set(CONTRACT)


@pytest.mark.parametrize("name", sorted(CONTRACT))
def test_columns_match_the_brief_exactly(name):
    cols = [e.colname for e in TABLES[name].tableElts if isinstance(e, ast.ColumnDef)]
    assert sorted(cols) == sorted(CONTRACT[name])


def test_everything_is_idempotent():
    assert all(s.if_not_exists for s in TABLES.values())
    for s in STMTS:
        if isinstance(s, ast.IndexStmt):
            assert s.if_not_exists, s.idxname
    assert SQL.count("DROP POLICY IF EXISTS") == SQL.count("CREATE POLICY")
    assert "ON CONFLICT (key) DO NOTHING" in SQL and "DROP TABLE" not in SQL.upper()


@pytest.mark.parametrize("name", sorted(set(CONTRACT) - NO_TENANT - {"suppression_list"}))
def test_tenant_id_not_null_default_agency_self(name):
    assert re.search(r"tenant_id TEXT (PRIMARY KEY|NOT NULL) DEFAULT 'agency_self'", table_sql(name))


def test_ma2_dual_unique_on_leads():
    leads = flat(table_sql("leads"))
    assert "CONSTRAINT uq_leads_tenant_email UNIQUE (tenant_id, email_lower)" in leads
    idx = flat(re.search(r"CREATE UNIQUE INDEX IF NOT EXISTS uq_leads_tenant_person.*?;", SQL, re.S).group(0))
    assert "ON leads (tenant_id, person_fingerprint) WHERE person_fingerprint IS NOT NULL" in idx


def test_sd16_suppression_tiers_and_nullable_tenant():
    sup = flat(table_sql("suppression_list"))
    assert "tenant_id TEXT," in sup
    assert "suppression_tier IN ('GLOBAL', 'TENANT_SCOPED')" in sup
    assert "suppression_tier = 'GLOBAL' AND tenant_id IS NULL" in sup
    assert "suppression_tier = 'TENANT_SCOPED' AND tenant_id IS NOT NULL" in sup
    assert "scope IN ('EMAIL', 'DOMAIN')" in sup and "email_sha256" in sup
    assert "CREATE POLICY global_read ON suppression_list FOR SELECT" in SQL


def test_enum_checks_from_the_brief():
    s = flat(table_sql("sender_accounts"))
    for value in ("'APP_PASSWORD', 'XOAUTH2'", "'US', 'IN', 'UK'", "'THROTTLE_COOLDOWN'", "'AUTH_PAUSED'"):
        assert value in s
    assert "sender_credentials_enc TEXT NOT NULL CHECK (sender_credentials_enc LIKE 'gAAAAA%')" in s
    assert "'SENDING_LOCKED', 'SENT', 'BOUNCED', 'COPY_ERROR'" in flat(table_sql("outreach_messages"))
    assert "'REFERRAL_HOT', 'UNTRACKED', 'OOO', 'UNCERTAIN'" in flat(table_sql("approval_queue"))
    assert "action_uuid UUID NOT NULL DEFAULT gen_random_uuid() UNIQUE" in flat(table_sql("approval_queue"))
    assert "'SUPER_ADMIN', 'SUBSCRIBER', 'COMMUNITY_FREE'" in flat(table_sql("users"))
    assert "'PRIMARY', 'PROMOTIONS', 'SPAM'" in flat(table_sql("seed_placement_logs"))


def test_composite_primary_keys():
    assert "PRIMARY KEY (sheet_id, tab_name)" in table_sql("sync_checkpoints")
    assert "PRIMARY KEY (tenant_id, company_domain)" in table_sql("company_locks")
    assert "PRIMARY KEY (rollup_date_utc, tenant_id)" in table_sql("dashboard_daily_rollups")


def test_system_config_safe_defaults():
    for pair in ("'GLOBAL_SEND_ENABLED', 'false'", "'DRY_RUN', 'true'", "'APPROVAL_MODE', 'true'",
                 "'REPLY_MODE', 'APPROVAL'", "'INDIA_DPDP_STRICT_MODE', 'false'"):
        assert pair in SQL


@pytest.mark.parametrize("name", sorted(set(CONTRACT) - {"sync_checkpoints", "sync_dead_letter",
                                                           "mx_domain_cache", "system_config"}))
def test_rls_enabled_forced_with_policy(name):
    assert f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY;" in SQL
    assert f"ALTER TABLE {name} FORCE ROW LEVEL SECURITY;" in SQL
    policy = flat(re.search(rf"CREATE POLICY tenant_isolation ON {name}\b.*?;", SQL, re.S).group(0))
    if name == "seed_placement_logs":
        assert "sender_id IN (SELECT id FROM sender_accounts)" in policy
    else:
        assert f"USING ({GLOBAL_SQL}) WITH CHECK ({GLOBAL_SQL})" in policy


def test_audit_log_is_append_only():
    assert "BEFORE UPDATE OR DELETE ON admin_audit_log" in flat(SQL)
