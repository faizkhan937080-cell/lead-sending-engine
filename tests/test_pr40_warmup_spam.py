"""PR #40: WARMUP spam is judged at 50% after 10 checks and throttled to a recovery pace; ACTIVE keeps the strict 0.10% guard."""
import random
from datetime import datetime, timedelta, timezone

from engine import health_pause, seed_test, warmup, warmup_plan
from tests import sender_kit
from tests.helpers import add_sender

NOW = datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc)
ENV = {"WARMUP_HMAC_KEY": "unit-test-key"}


def status(pg, sid):
    return pg.execute("SELECT status FROM sender_accounts WHERE id = %s", (sid,)).fetchone()[0]


def checks(pg, sid, spam, ok):
    for i in range(spam + ok):
        seed_test.record_placement(pg, sid, "x.example", "SPAM" if i < spam else "PRIMARY", f"<m{sid}-{i}@x>")


def test_warmup_with_30_percent_spam_stays_in_warmup(pg):
    sid = add_sender(pg, "w@gmail.com", status="WARMUP")
    checks(pg, sid, spam=3, ok=7)
    assert health_pause.sweep(pg, NOW) == {} and status(pg, sid) == "WARMUP"


def test_warmup_spam_over_50_percent_after_10_checks_is_paused(pg):
    sid = add_sender(pg, "w@gmail.com", status="WARMUP")
    checks(pg, sid, spam=6, ok=4)
    assert list(health_pause.sweep(pg, NOW)) == [sid] and status(pg, sid) == "AUTO_PAUSED"
    meta = pg.execute("SELECT metadata_json FROM admin_audit_log WHERE action = 'AUTO_PAUSE'").fetchone()[0]
    assert meta["was"] == "WARMUP" and "WARMUP_SPAM_RATE" in meta["reason"]


def test_warmup_with_high_spam_but_under_10_checks_is_not_paused(pg):
    sid = add_sender(pg, "w@gmail.com", status="WARMUP")
    checks(pg, sid, spam=4, ok=1)
    assert health_pause.sweep(pg, NOW) == {} and status(pg, sid) == "WARMUP"


def test_active_mailbox_keeps_the_strict_limit(pg):
    sid = add_sender(pg, "a@gmail.com", status="ACTIVE")
    checks(pg, sid, spam=1, ok=9)                         # 10% is far over 0.10%
    assert list(health_pause.sweep(pg, NOW)) == [sid] and status(pg, sid) == "AUTO_PAUSED"


def test_a_spammy_warmup_mailbox_sends_2_to_4_a_day_and_logs_the_throttle(pg):
    a = add_sender(pg, "a@gmail.com", status="WARMUP", warmup_day=5, key=sender_kit.KEY)
    add_sender(pg, "b@gmail.com", status="WARMUP", warmup_day=5, key=sender_kit.KEY)
    pg.execute("UPDATE sender_accounts SET last_warmup_utc_date = %s", (NOW.date(),))
    pg.execute("INSERT INTO seed_placement_logs (sender_id, domain, placement, tested_at_utc) VALUES (%s, 'x.example', 'SPAM', %s)", (a, NOW - timedelta(hours=5)))
    rng, day = random.Random(3), NOW.replace(hour=0)
    for k in range(48):
        warmup.warm_tick(pg, lambda s, m: None, day + timedelta(minutes=30 * k), rng, ENV)
    sent = pg.execute("SELECT count(*) FROM warmup_sends WHERE sender_id = %s AND kind = 'FRESH'", (a,)).fetchone()[0]
    assert 2 <= sent <= 4 and status(pg, a) == "WARMUP"
    n = pg.execute("SELECT count(*) FROM ops_events WHERE kind = 'WARMUP_RECOVERY_THROTTLE' AND sender_id = %s", (a,)).fetchone()[0]
    assert n == 1                                            # one row per mailbox per day, not per tick
    assert warmup_plan.RECOVERY_PER_DAY == (2, 4)
