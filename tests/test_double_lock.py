"""PR #25: no cold email unless flags + APPROVED lead + ACTIVE mailbox with a verified placement pass."""
from engine import double_lock, graduation, health_pause, seed_test
from tests.helpers import add_sender
from tests.sender_kit import KEY, flags, go, leads


def test_unverified_mailbox_sends_nothing(pg):
    flags(pg)
    sid = add_sender(pg, "faiz@gmail.com", key=KEY, daily_limit=15, verified_placement_pass=False)
    leads(pg, 2)
    out, smtp = go(pg, sid)
    assert out == {"stopped": "placement_not_verified"} and smtp.messages == []


def test_a_non_approved_lead_never_gets_a_first_email_even_with_approval_mode_off(pg):
    flags(pg, approval="false")
    sid = add_sender(pg, "faiz@gmail.com", key=KEY, daily_limit=15)
    leads(pg, 2, status="NEW")
    out, smtp = go(pg, sid)
    assert smtp.messages == [] and out.get("sent", 0) == 0


def test_flags_are_read_live_before_each_send(pg):
    sid = add_sender(pg, "faiz@gmail.com", key=KEY, daily_limit=15)
    lead = {"sequence_step": 0, "status": "APPROVED"}
    flags(pg, dry="true")
    assert double_lock.check(pg, sid, lead) == "dry_run"
    flags(pg, dry="false", send="false")
    assert double_lock.check(pg, sid, lead) == "kill_switch"
    flags(pg, dry="false", send="true")
    assert double_lock.check(pg, sid, lead) is None
    pg.execute("UPDATE sender_accounts SET status = 'AUTO_PAUSED' WHERE id = %s", (sid,))
    assert double_lock.check(pg, sid, lead) == "sender_not_active"


def test_verified_flag_follows_the_live_placement_window(pg):
    sid = add_sender(pg, "w@gmail.com", status="WARMUP")
    for i in range(10):
        seed_test.record_placement(pg, sid, "x.example", "PRIMARY", f"<m{i}@x>")
    graduation.refresh_pass(pg)
    flag = lambda: pg.execute("SELECT verified_placement_pass FROM sender_accounts WHERE id = %s", (sid,)).fetchone()[0]
    assert flag() is True
    for i in range(3):
        seed_test.record_placement(pg, sid, "x.example", "SPAM", f"<s{i}@x>")
    graduation.refresh_pass(pg)
    assert flag() is False
    pg.execute("UPDATE sender_accounts SET status = 'STANDBY' WHERE id = %s", (sid,))
    health_pause.sweep(pg, __import__("datetime").datetime.now(__import__("datetime").timezone.utc))
    assert flag() is False


def test_follow_ups_to_a_contacted_lead_keep_their_own_gates():
    assert double_lock.lead_reason({"sequence_step": 1, "status": "CONTACTED"}) is None
    assert double_lock.lead_reason({"sequence_step": 0, "status": "NEW"}) == "lead_not_approved"
