"""PR #22: a spam or bounce spike pauses a WARMUP/ACTIVE mailbox and the reason is audited."""
from datetime import datetime, timedelta, timezone

from engine import health_pause, seed_test
from tests.helpers import add_lead, add_sender

NOW = datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc)


def status(pg, sid):
    return pg.execute("SELECT status FROM sender_accounts WHERE id = %s", (sid,)).fetchone()[0]


def checks(pg, sid, spam, ok):
    for i in range(spam + ok):
        seed_test.record_placement(pg, sid, "x.example", "SPAM" if i < spam else "PRIMARY", f"<m{i}@x>")


def test_spam_spike_pauses_an_active_mailbox_and_writes_the_reason(pg):
    sid = add_sender(pg, "a@gmail.com", status="ACTIVE")
    checks(pg, sid, spam=1, ok=9)
    assert health_pause.sweep(pg, NOW).keys() == {sid}
    assert status(pg, sid) == "AUTO_PAUSED"
    meta = pg.execute("SELECT metadata_json FROM admin_audit_log WHERE action = 'AUTO_PAUSE' "
                      "AND target_id = %s", (str(sid),)).fetchone()[0]
    assert meta["was"] == "ACTIVE" and "SPAM_RATE" in meta["reason"]


def test_a_warmup_mailbox_is_paused_too(pg):
    sid = add_sender(pg, "w@gmail.com", status="WARMUP")
    checks(pg, sid, spam=2, ok=3)
    health_pause.sweep(pg, NOW)
    assert status(pg, sid) == "AUTO_PAUSED"


def test_clean_or_thin_data_never_pauses(pg):
    clean = add_sender(pg, "c@gmail.com", status="ACTIVE")
    thin = add_sender(pg, "t@gmail.com", status="ACTIVE")
    checks(pg, clean, spam=0, ok=10)
    checks(pg, thin, spam=2, ok=1)                      # only 3 checks: too few to judge
    assert health_pause.sweep(pg, NOW) == {}
    assert status(pg, clean) == status(pg, thin) == "ACTIVE"


def test_bounce_rate_pauses_after_enough_sends(pg):
    sid = add_sender(pg, "b@gmail.com", status="ACTIVE")
    for i in range(20):
        lead = add_lead(pg, f"l{i}@co{i}.example")
        pg.execute("INSERT INTO outreach_messages (lead_id, sender_id, status, sent_at_utc) "
                   "VALUES (%s, %s, %s, %s)", (lead, sid, "BOUNCED" if i < 1 else "SENT", NOW - timedelta(days=1)))
    reason = health_pause.breach(pg, sid, NOW)
    assert reason and reason.startswith("BOUNCE_RATE")


def test_other_statuses_are_left_alone(pg):
    sid = add_sender(pg, "s@gmail.com", status="STANDBY")
    checks(pg, sid, spam=5, ok=0)
    assert health_pause.sweep(pg, NOW) == {} and status(pg, sid) == "STANDBY"
