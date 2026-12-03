"""PR #34 ML warehouse: anonymized, idempotent, never breaks the workflow."""
import json
from datetime import datetime, timezone

from analytics import ml_capture
from tests.helpers import add_sender

NOW = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)
EMAIL = "someone.real@acme-example.com"


def _seed(pg):
    sid = add_sender(pg, "warm@gmail.com", status="WARMUP")
    lead = pg.execute("INSERT INTO leads (email_lower, company_name, signal_category, status) VALUES (%s, 'Acme Real Co', "
                      "'hiring', 'SENT') RETURNING id", (EMAIL,)).fetchone()[0]
    pg.execute("INSERT INTO outreach_messages (lead_id, sender_id, subject, body_text, status, sent_at_utc, copy_angle_id) "
               "VALUES (%s, %s, 'secret subject', 'hello Acme Real Co this is a private body', 'SENT', %s, 'hiring')",
               (lead, sid, NOW))
    pg.execute("INSERT INTO approval_queue (lead_id, sender_id, from_email, intent_class, status, created_at) "
               "VALUES (%s, %s, %s, 'POSITIVE', 'PENDING', %s)", (lead, sid, EMAIL, NOW))
    return sid


def test_sweep_stores_hashes_only_and_is_idempotent(pg, pg_factory):
    _seed(pg)
    env = {"ML_HASH_SALT": "unit-test-salt"}
    out = ml_capture.sweep(pg_factory, env=env, now=NOW)
    assert out["outcomes"] == 2 and out["snapshots"] >= 1
    ml_capture.sweep(pg_factory, env=env, now=NOW)
    assert pg.execute("SELECT count(*) FROM ml_outreach_outcomes").fetchone()[0] == 2
    dump = json.dumps([list(r) for t in ("ml_outreach_outcomes", "ml_deliverability_snapshots", "ml_human_feedback")
                       for r in pg.execute(f"SELECT * FROM {t}").fetchall()], default=str).lower()
    for secret in ("someone.real", "acme", "secret subject", "private body", "warm@gmail", "@"):
        assert secret not in dump
    row = pg.execute("SELECT entity_hash, word_count, reply_category FROM ml_outreach_outcomes "
                     "WHERE event_type = 'REPLY'").fetchone()
    assert len(row[0]) == 32 and row[2] == "POSITIVE"
    assert pg.execute("SELECT word_count FROM ml_outreach_outcomes WHERE event_type = 'SENT'").fetchone()[0] == 9


def test_hash_depends_on_salt_and_kind():
    a, b = ml_capture.salt_from({"ML_HASH_SALT": "x"}), ml_capture.salt_from({"ML_HASH_SALT": "y"})
    assert ml_capture.hash_id(a, "lead", 1) != ml_capture.hash_id(b, "lead", 1)
    assert ml_capture.hash_id(a, "lead", 1) != ml_capture.hash_id(a, "sender", 1)


def test_failure_never_raises():
    def broken():
        raise RuntimeError("db down")
    assert ml_capture.safe_sweep(broken, env={}) is None


def test_backup_covers_ml_tables():
    from db import backup
    assert {"ml_outreach_outcomes", "ml_deliverability_snapshots", "ml_human_feedback"} <= set(backup.TABLES)
