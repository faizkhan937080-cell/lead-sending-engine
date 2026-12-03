"""PR #29: mailbox control panel (pause / resume / remove) through the SET_SENDER worker command."""
from ops import command_handlers
from tests.helpers import Tracker, add_sender, add_lead
from tests.inbox_kit import sent


def run(pg, sid, action):
    return command_handlers.run_one("SET_SENDER", "agency_self", {"sender_id": sid, "action": action, "actor": "o@example.com"}, {}, Tracker(pg))


def state(pg, sid):
    return pg.execute("SELECT status, paused_from, daily_limit FROM sender_accounts WHERE id = %s", (sid,)).fetchone()


def test_pause_remembers_the_old_status_and_resume_restores_it(pg):
    sid = add_sender(pg, "s1@gmail.example", status="WARMUP", daily_limit=5)
    assert run(pg, sid, "PAUSE") == "SENDER_PAUSED" and state(pg, sid) == ("PAUSED", "WARMUP", 5)
    assert run(pg, sid, "PAUSE") == "NOT_ALLOWED"
    assert run(pg, sid, "RESUME") == "SENDER_RESUMED" and state(pg, sid) == ("WARMUP", None, 5)
    assert run(pg, sid, "RESUME") == "NOT_ALLOWED"


def test_engine_paused_mailbox_cannot_be_paused_or_resumed_by_hand(pg):
    sid = add_sender(pg, "s2@gmail.example", status="AUTH_PAUSED")
    assert run(pg, sid, "PAUSE") == "NOT_ALLOWED" and run(pg, sid, "RESUME") == "NOT_ALLOWED"


def test_remove_wipes_the_password_keeps_history_releases_leads_and_audits(pg):
    sid = add_sender(pg, "s3@gmail.example", status="ACTIVE", daily_limit=10)
    lid = add_lead(pg, "p1@co1.example", status="CONTACTED", sticky_sender_id=sid)
    sent(pg, sid, lid, 1, "<o1@gmail.example>", "Hello")
    assert run(pg, sid, "REMOVE") == "SENDER_REMOVED"
    assert state(pg, sid) == ("REMOVED", None, 0)
    assert pg.execute("SELECT sender_credentials_enc FROM sender_accounts WHERE id = %s", (sid,)).fetchone()[0] == "gAAAAA-removed-mailbox"
    assert pg.execute("SELECT count(*) FROM outreach_messages WHERE sender_id = %s", (sid,)).fetchone()[0] == 1
    assert pg.execute("SELECT sticky_sender_id FROM leads WHERE id = %s", (lid,)).fetchone()[0] is None
    assert pg.execute("SELECT count(*) FROM admin_audit_log WHERE action = 'REMOVE_SENDER'").fetchone()[0] == 1
    assert run(pg, sid, "REMOVE") == "NOT_ALLOWED" and run(pg, 9999, "PAUSE") == "NOT_FOUND"
