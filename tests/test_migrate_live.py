"""Runs db/migrate.py against a real Postgres. Needs TEST_DATABASE_URL (CI provides one).

Uses a throwaway schema, so it never touches existing data. Needs a role that can SET ROLE.
"""
import os
import uuid

import psycopg
import pytest

from db import migrate, vault

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


@pytest.fixture
def conn():
    schema = "lse_" + uuid.uuid4().hex[:10]
    with psycopg.connect(URL, autocommit=True) as c:
        c.execute(f"CREATE SCHEMA {schema}")
        c.execute(f"SET search_path TO {schema}")
        c.schema = schema
        yield c
        c.execute("RESET ROLE")
        c.execute(f"DROP SCHEMA {schema} CASCADE")


def scalar(conn, sql, params=None):
    return conn.execute(sql, params).fetchone()[0]


def count_tables(conn):
    return scalar(conn, "SELECT count(*) FROM pg_tables WHERE schemaname = %s", (conn.schema,))


def test_runs_twice_with_zero_errors_and_makes_20_tables(conn):
    names = ["001_init_schema.sql", "002_sync_safety.sql", "003_warmup.sql", "004_inbox.sql",
             "005_dashboard.sql", "006_polish.sql", "007_suppression_command.sql", "008_sender_command.sql",
             "009_autopause_placement.sql", "010_warmup_reply_queue.sql",
             "011_verified_placement.sql", "012_ops_events.sql",
             "013_send_reply_command.sql", "014_backup_runs.sql",
             "015_clean_inbox_junk.sql", "016_sender_lifecycle.sql", "017_copy_studio.sql", "018_ml_warehouse.sql", "019_warmup_bots.sql", "020_ai_reply.sql", "021_resume_warmup.sql", "022_hardening_and_risk_shield.sql"]
    assert migrate.run(conn) == names
    assert migrate.run(conn) == []                        # recorded files are skipped
    assert migrate.run(conn, replay=True) == names        # and every file is still safe to re-run
    assert count_tables(conn) == 34  # + copy_angles, copy_templates (PR #31), 3 ml_* tables (PR #34), warmup_sends, bot_feedback_rules (PR #38), ai_reply_settings, ai_reply_queue (PR #39), system_risk_alerts (PR #42)
    assert scalar(conn, "SELECT count(*) FROM system_config") == 5


def test_seed_defaults_survive_rerun_and_owner_edits(conn):
    migrate.run(conn)
    conn.execute("UPDATE system_config SET value = 'false' WHERE key = 'DRY_RUN'")
    migrate.run(conn)
    assert scalar(conn, "SELECT value FROM system_config WHERE key = 'DRY_RUN'") == "false"
    assert scalar(conn, "SELECT value FROM system_config WHERE key = 'GLOBAL_SEND_ENABLED'") == "false"


def test_ma2_one_lead_per_human_per_tenant(conn):
    migrate.run(conn)
    ins = "INSERT INTO leads (tenant_id, email_lower, person_fingerprint) VALUES (%s, %s, %s)"
    conn.execute(ins, ("t1", "a@x.test", "fp1"))
    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute(ins, ("t1", "b@x.test", "fp1"))      # 2nd email, same human
    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute(ins, ("t1", "a@x.test", "fp2"))      # same email twice
    conn.execute(ins, ("t2", "a@x.test", "fp1"))          # other tenant is fine
    conn.execute(ins, ("t1", "c@x.test", None))
    conn.execute(ins, ("t1", "d@x.test", None))           # NULL fingerprints never collide


def test_plaintext_sender_credentials_rejected_by_database(conn):
    migrate.run(conn)
    ins = ("INSERT INTO sender_accounts (email, provider, auth_type, sender_credentials_enc, geo_pool)"
           " VALUES (%s, 'gmail', 'APP_PASSWORD', %s, 'US')")
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(ins, ("s1@x.test", "plain-password"))
    conn.execute(ins, ("s1@x.test", vault.encrypt("pw-1", key=vault.generate_key())))


def test_suppression_tiers_enforced(conn):
    migrate.run(conn)
    ins = ("INSERT INTO suppression_list (tenant_id, suppression_tier, scope, email_lower)"
           " VALUES (%s, %s, 'EMAIL', 'z@x.test')")
    conn.execute(ins, (None, "GLOBAL"))
    conn.execute(ins, ("t1", "TENANT_SCOPED"))
    for bad in (("t1", "GLOBAL"), (None, "TENANT_SCOPED")):
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(ins, bad)


def test_audit_log_is_append_only(conn):
    migrate.run(conn)
    conn.execute("INSERT INTO admin_audit_log (actor_email, action) VALUES ('o@x.test', 'login')")
    with pytest.raises(psycopg.errors.RaiseException):
        conn.execute("UPDATE admin_audit_log SET action = 'x'")
    with pytest.raises(psycopg.errors.RaiseException):
        conn.execute("DELETE FROM admin_audit_log")


def test_rls_isolates_tenants_for_a_normal_role(conn):
    migrate.run(conn)
    role = "rls_" + uuid.uuid4().hex[:8]
    conn.execute(f"CREATE ROLE {role} NOLOGIN")
    conn.execute(f"GRANT USAGE ON SCHEMA {conn.schema} TO {role}")
    conn.execute(f"GRANT ALL ON ALL TABLES IN SCHEMA {conn.schema} TO {role}")
    conn.execute(f"GRANT ALL ON ALL SEQUENCES IN SCHEMA {conn.schema} TO {role}")
    try:
        conn.execute(f"SET ROLE {role}")
        ins = "INSERT INTO leads (tenant_id, email_lower) VALUES (%s, %s)"
        conn.execute("SELECT set_config('app.current_tenant_id', 'tenant_a', false)")
        conn.execute(ins, ("tenant_a", "a@x.test"))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(ins, ("tenant_b", "b@x.test"))   # cannot write another tenant
        conn.execute("SELECT set_config('app.current_tenant_id', 'tenant_b', false)")
        assert scalar(conn, "SELECT count(*) FROM leads") == 0
        conn.execute("SELECT set_config('app.current_tenant_id', '', false)")
        assert scalar(conn, "SELECT count(*) FROM leads") == 0   # no tenant set = sees nothing
    finally:
        conn.execute("RESET ROLE")
        conn.execute(f"DROP OWNED BY {role}")
        conn.execute(f"DROP ROLE {role}")


def test_live_database_with_newer_command_rows_is_baselined_not_replayed(conn):
    """The old blocker: dashboard_commands rows newer than 006's CHECK made a full replay fail."""
    migrate.run(conn)
    conn.execute("DELETE FROM schema_migrations")                 # a live DB from before the tracker existed
    conn.execute("INSERT INTO dashboard_commands (command, action_uuid, actor_email) "
                 "VALUES ('SET_SENDER', gen_random_uuid(), 'owner')")
    assert migrate.run(conn) == ["012_ops_events.sql",
             "013_send_reply_command.sql", "014_backup_runs.sql",
             "015_clean_inbox_junk.sql", "016_sender_lifecycle.sql", "017_copy_studio.sql", "018_ml_warehouse.sql", "019_warmup_bots.sql", "020_ai_reply.sql", "021_resume_warmup.sql", "022_hardening_and_risk_shield.sql"]        # 001-011 baselined, only the newer file runs
    assert scalar(conn, "SELECT count(*) FROM schema_migrations") == len(migrate.list_migrations())
    assert scalar(conn, "SELECT count(*) FROM dashboard_commands") == 1
