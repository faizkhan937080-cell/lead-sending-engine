from datetime import timedelta

from engine import sticky_hold
from tests.helpers import add_lead, add_sender
from tests.inbox_kit import NOW, one, sent


def lead_on(pg, sender_status, due=True, step=1):
    sid = add_sender(pg, "faiz@gmail.example", status=sender_status, daily_limit=15)
    lid = add_lead(pg, "p1@co1.example", status="CONTACTED", sequence_step=step, sticky_sender_id=sid, lead_score=70,
                   next_send_at_utc=NOW - timedelta(hours=1) if due else NOW + timedelta(days=2))
    sent(pg, sid, lid, 1, "<o1@gmail.example>", "Quick question")
    return sid, lid


def state(pg):
    return pg.execute("SELECT status, sticky_sender_id IS NULL, sequence_step FROM leads").fetchone()


def test_x11_due_followup_with_a_down_sender_is_held(pg):
    lead_on(pg, "AUTH_PAUSED")
    assert sticky_hold.run(pg, NOW)["held"] == 1
    assert one(pg, "SELECT status FROM leads") == "PAUSED_SENDER_HOLD" and one(pg, "SELECT hold_started_utc FROM leads") == NOW


def test_x11_healthy_sender_or_not_yet_due_is_never_held(pg):
    lead_on(pg, "ACTIVE")
    assert sticky_hold.run(pg, NOW)["held"] == 0
    pg.execute("DELETE FROM outreach_messages"); pg.execute("DELETE FROM leads"); pg.execute("DELETE FROM sender_accounts")
    lead_on(pg, "AUTH_PAUSED", due=False)
    assert sticky_hold.run(pg, NOW)["held"] == 0


def test_x11_a_short_throttle_cooldown_is_not_a_deadlock(pg):
    lead_on(pg, "THROTTLE_COOLDOWN")
    assert sticky_hold.run(pg, NOW)["held"] == 0


def test_x11_deleted_sender_counts_as_down(pg):
    sid, lid = lead_on(pg, "ACTIVE")
    pg.execute("UPDATE leads SET sticky_sender_id = NULL")
    assert sticky_hold.run(pg, NOW)["held"] == 1


def test_x11_hold_resumes_when_the_sender_comes_back(pg):
    sid, lid = lead_on(pg, "AUTH_PAUSED")
    sticky_hold.run(pg, NOW)
    pg.execute("UPDATE sender_accounts SET status = 'ACTIVE'")
    assert sticky_hold.run(pg, NOW + timedelta(days=1))["resumed"] == 1
    assert state(pg) == ("CONTACTED", False, 1)


def test_x11_hold_lasts_at_most_5_days_then_30_day_cooldown(pg):
    lead_on(pg, "AUTH_PAUSED")
    sticky_hold.run(pg, NOW)
    assert sticky_hold.run(pg, NOW + timedelta(days=4, hours=23))["aborted"] == 0
    assert sticky_hold.run(pg, NOW + timedelta(days=5))["aborted"] == 1
    assert state(pg) == ("SENDER_ABORTED_COOLDOWN", True, 1)
    assert one(pg, "SELECT next_send_at_utc FROM leads") == NOW + timedelta(days=35)


def test_x11_after_30_days_the_lead_restarts_with_a_fresh_email_1_from_a_healthy_sender(pg):
    from engine import selector
    sid, lid = lead_on(pg, "AUTH_PAUSED")
    sticky_hold.run(pg, NOW)
    sticky_hold.run(pg, NOW + timedelta(days=5))
    later = NOW + timedelta(days=36)
    assert sticky_hold.run(pg, later)["restarted"] == 1
    assert state(pg) == ("APPROVED", True, 0)
    assert one(pg, "SELECT touch_number FROM outreach_messages") == 101                 # old thread archived
    healthy = add_sender(pg, "second@gmail.example", status="ACTIVE", daily_limit=15)
    picked = selector.select_candidates(pg, "agency_self", healthy, True, later)
    assert [p["id"] for p in picked] == [lid]
    from engine import outbox
    assert outbox.thread_info(pg, "agency_self", lid) == (None, [], None)               # new Email 1 starts a new thread


def test_x11_other_sticky_statuses_are_left_alone(pg):
    lead_on(pg, "AUTH_PAUSED")
    pg.execute("UPDATE leads SET status = 'REPLIED'")
    assert sticky_hold.run(pg, NOW) == {"held": 0, "resumed": 0, "aborted": 0, "restarted": 0}
