import json

import pytest
from psycopg.types.json import Jsonb

from db import erase_lead as er
from safety.suppression import add_suppression, check_suppressed, email_sha256
from tests.helpers import add_lead, add_sender

EMAIL = "victim@corp.example"


def _everything(pg, tenant="agency_self"):
    sender = add_sender(pg, "s@x.example", tenant=tenant)
    lead = add_lead(pg, EMAIL, tenant=tenant, full_name="Victim Person")
    pg.execute("INSERT INTO outreach_messages (tenant_id, lead_id, sender_id, subject, body_text)"
               " VALUES (%s, %s, %s, 'hi victim', 'body')", (tenant, lead, sender))
    pg.execute("INSERT INTO approval_queue (tenant_id, lead_id, from_email, intent_class)"
               " VALUES (%s, %s, %s, 'POSITIVE')", (tenant, lead, EMAIL))
    pg.execute("INSERT INTO sync_dead_letter (sheet_id, row_number, raw_payload_json, error_reason)"
               " VALUES ('s', 4, %s, 'bad')", (Jsonb({"Email": "Victim@Corp.example"}),))
    pg.execute("INSERT INTO sync_dead_letter (sheet_id, row_number, raw_payload_json, error_reason)"
               " VALUES ('s', 5, %s, 'bad')", (Jsonb({"Email": "other@corp.example"}),))
    add_suppression(pg, tenant, "EMAIL", "UNSUBSCRIBE", email=EMAIL)


def _dump(pg):
    """Every text cell in every PII table, as one lowercase string."""
    out = []
    for table in ("leads", "outreach_messages", "approval_queue", "sync_dead_letter",
                  "suppression_list", "admin_audit_log"):
        out += [json.dumps(r, default=str) for r in pg.execute(f"SELECT * FROM {table}").fetchall()]
    return " ".join(out).lower()


def test_erase_removes_every_trace_of_the_address(pg):
    _everything(pg)
    counts = er.erase_lead(pg, "agency_self", EMAIL)
    assert counts == {"outreach_messages": 1, "approval_queue": 1, "leads": 1, "dead_letter": 1}
    blob = _dump(pg)
    assert EMAIL not in blob and "victim" not in blob
    assert pg.execute("SELECT count(*) FROM sync_dead_letter").fetchone()[0] == 1   # unrelated row kept


def test_only_the_hash_survives_and_still_suppresses(pg):
    _everything(pg)
    er.erase_lead(pg, "agency_self", " Victim@Corp.Example ")
    rows = pg.execute("SELECT email_lower, email_sha256, reason, scope FROM suppression_list").fetchall()
    assert rows == [(None, email_sha256(EMAIL), "ERASURE", "EMAIL")]
    assert check_suppressed(pg, "agency_self", EMAIL).reason == "ERASURE"


def test_global_suppression_stays_global_as_hash(pg):
    add_suppression(pg, "agency_self", "EMAIL", "HARD_BOUNCE", email=EMAIL)
    er.erase_lead(pg, "agency_self", EMAIL)
    tiers = {r[0] for r in pg.execute("SELECT suppression_tier FROM suppression_list").fetchall()}
    assert tiers == {"GLOBAL", "TENANT_SCOPED"}
    assert pg.execute("SELECT count(*) FROM suppression_list WHERE email_lower IS NOT NULL").fetchone()[0] == 0
    assert check_suppressed(pg, "other_tenant", EMAIL).tier == "GLOBAL"


def test_erasing_twice_and_unknown_address_are_harmless(pg):
    _everything(pg)
    er.erase_lead(pg, "agency_self", EMAIL)
    again = er.erase_lead(pg, "agency_self", EMAIL)
    assert again == {"outreach_messages": 0, "approval_queue": 0, "leads": 0, "dead_letter": 0}
    assert er.erase_lead(pg, "agency_self", "nobody@corp.example")["leads"] == 0
    assert pg.execute("SELECT count(*) FROM suppression_list").fetchone()[0] == 2   # one hash per erased address


def test_other_tenants_data_is_untouched(pg):
    add_lead(pg, EMAIL, tenant="t2")
    add_lead(pg, EMAIL, tenant="agency_self")
    er.erase_lead(pg, "agency_self", EMAIL)
    assert pg.execute("SELECT tenant_id FROM leads").fetchall() == [("t2",)]


def test_audit_row_has_hash_prefix_not_the_address(pg):
    er.erase_lead(pg, "agency_self", EMAIL)
    action, target = pg.execute("SELECT action, target_id FROM admin_audit_log").fetchone()
    assert action == "ERASE_LEAD" and target == email_sha256(EMAIL)[:16]


def test_failure_rolls_everything_back(pg, monkeypatch):
    _everything(pg)
    monkeypatch.setattr(er, "_delete", lambda conn, sql, params:
                        (_ for _ in ()).throw(RuntimeError("db died")) if "approval_queue" in sql
                        else conn.execute(sql + " RETURNING 1", params).rowcount)
    with pytest.raises(RuntimeError):
        er.erase_lead(pg, "agency_self", EMAIL)
    assert pg.execute("SELECT count(*) FROM leads").fetchone()[0] == 1
    assert pg.execute("SELECT count(*) FROM outreach_messages").fetchone()[0] == 1


@pytest.mark.parametrize("bad", ["", "no-at-sign", None])
def test_needs_a_real_email(pg, bad):
    with pytest.raises(ValueError):
        er.erase_lead(pg, "agency_self", bad)
