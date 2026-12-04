"""PR #39 (RB1): an AI reply goes out only when global, mailbox and thread switches all allow it; undo window honoured."""
from datetime import datetime, timedelta, timezone

from engine import ai_reply_gate as gate
from ops import dashboard_commands
from ops.reply_command import send_reply
from smoke_test.fakes import FakeSMTPServer
from tests.helpers import Tracker
from tests.test_reply_command import KEY, one, setup

NOW = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)


def set_mode(pg, level, ref, mode):
    pg.execute("INSERT INTO ai_reply_settings (level, ref, mode) VALUES (%s, %s, %s) ON CONFLICT (tenant_id, level, ref) "
               "DO UPDATE SET mode = EXCLUDED.mode", (level, str(ref), mode))


def sender_of(pg, qid):
    return one(pg, "SELECT sender_id FROM approval_queue WHERE id = %s", qid)


def test_default_is_manual_everywhere(pg):
    lid, qid = setup(pg)
    assert gate.allowed(pg, "agency_self", sender_of(pg, qid), qid) is False


def test_every_level_must_be_on_and_any_off_blocks(pg):
    lid, qid = setup(pg)
    sid = sender_of(pg, qid)
    set_mode(pg, "GLOBAL", "", "AI_AUTO")
    assert gate.allowed(pg, "agency_self", sid, qid) is False          # mailbox still Manual
    set_mode(pg, "MAILBOX", sid, "AI_AUTO")
    assert gate.allowed(pg, "agency_self", sid, qid) is True           # thread has no switch yet = ON
    set_mode(pg, "THREAD", qid, "MANUAL")
    assert gate.allowed(pg, "agency_self", sid, qid) is False
    set_mode(pg, "THREAD", qid, "AI_AUTO")
    set_mode(pg, "GLOBAL", "", "MANUAL")
    assert gate.allowed(pg, "agency_self", sid, qid) is False


def test_smtp_send_is_hard_blocked_when_a_switch_is_off(pg):
    lid, qid = setup(pg)
    smtp = FakeSMTPServer()
    assert send_reply(Tracker(pg), "agency_self", {"approval_id": qid, "body": "Hello", "auto": True}, KEY, smtp) == "AI_REPLY_OFF"
    assert smtp.messages == [] and one(pg, "SELECT status FROM leads WHERE id = %s", lid) != "HUMAN_HANDOFF"
    sid = sender_of(pg, qid)
    set_mode(pg, "GLOBAL", "", "AI_AUTO")
    set_mode(pg, "MAILBOX", sid, "AI_AUTO")
    assert send_reply(Tracker(pg), "agency_self", {"approval_id": qid, "body": "Hello", "auto": True}, KEY, smtp) == "SENT"


def queue(pg, qid, after):
    pg.execute("INSERT INTO ai_reply_queue (approval_id, sender_id, subject, body, confidence, quality, send_after_utc) "
               "VALUES (%s, %s, 'Re: x', 'Thanks, happy to help.', 90, 90, %s)", (qid, sender_of(pg, qid), after))


def test_undo_window_holds_then_releases_and_cancel_wins(pg):
    lid, qid = setup(pg)
    sid = sender_of(pg, qid)
    set_mode(pg, "GLOBAL", "", "AI_AUTO")
    set_mode(pg, "MAILBOX", sid, "AI_AUTO")
    queue(pg, qid, NOW + timedelta(minutes=2))
    assert gate.release_due(pg, "agency_self", NOW) == {"released": 0, "blocked": 0}          # still inside the 2 minutes
    assert gate.release_due(pg, "agency_self", NOW + timedelta(minutes=3)) == {"released": 1, "blocked": 0}
    assert one(pg, "SELECT payload_json->>'auto' FROM dashboard_commands WHERE command = 'SEND_REPLY'") == "true"
    queue(pg, qid, NOW)
    pg.execute("UPDATE ai_reply_queue SET status = 'CANCELLED' WHERE status = 'QUEUED'")
    assert gate.release_due(pg, "agency_self", NOW + timedelta(hours=1)) == {"released": 0, "blocked": 0}


def test_release_blocks_when_a_switch_was_turned_off_in_the_window(pg):
    lid, qid = setup(pg)
    sid = sender_of(pg, qid)
    set_mode(pg, "GLOBAL", "", "AI_AUTO")
    set_mode(pg, "MAILBOX", sid, "MANUAL")
    queue(pg, qid, NOW)
    assert gate.release_due(pg, "agency_self", NOW + timedelta(minutes=5)) == {"released": 0, "blocked": 1}
    assert one(pg, "SELECT count(*) FROM dashboard_commands WHERE command = 'SEND_REPLY'") == 0


def test_the_command_worker_releases_due_replies_first(pg):
    lid, qid = setup(pg)
    sid = sender_of(pg, qid)
    set_mode(pg, "GLOBAL", "", "AI_AUTO")
    set_mode(pg, "MAILBOX", sid, "AI_AUTO")
    queue(pg, qid, NOW)
    seen = []
    dashboard_commands.run(Tracker(pg), "agency_self", {}, now_fn=lambda: NOW + timedelta(minutes=3),
                           handler=lambda cmd, t, payload, env, cf: seen.append((cmd, payload.get("auto"))) or "OK")
    assert seen == [("SEND_REPLY", True)]
