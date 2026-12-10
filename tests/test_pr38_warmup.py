"""PR #38 WU1-WU2: micro-ticks, the progressive ramp, the pair cap, spam hold, two-turn replies, IMAP signals, telemetry."""
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from engine import warmup, warmup_plan, warmup_reply
from ops import recovery_warmup
from smoke_test.fakes import FakeSMTPServer
from tests import sender_kit
from tests.helpers import Tracker, add_sender
from tests.test_warmup_reply import NOIMAP, mids

ENV = {"WARMUP_HMAC_KEY": "unit-test-key"}
DAY = datetime(2026, 3, 10, 0, 0, tzinfo=timezone.utc)
HERE = Path(__file__).resolve().parent.parent


def pool(pg, n, day=1):
    ids = [add_sender(pg, f"m{i}@gmail.com", status="WARMUP", warmup_day=day, key=sender_kit.KEY) for i in range(n)]
    pg.execute("UPDATE sender_accounts SET last_warmup_utc_date = %s", (DAY.date(),))        # day already opened
    return ids


def whole_day(pg, seed=1):
    """Every 30-minute tick of one UTC day."""
    rng, total = random.Random(seed), 0
    for k in range(48):
        total += warmup.warm_tick(pg, lambda s, m: None, DAY + timedelta(minutes=30 * k), rng, ENV)["sent"]
    return total


def per_sender(pg):
    return dict(pg.execute("SELECT sender_id, count(*) FROM warmup_sends WHERE kind = 'FRESH' GROUP BY 1").fetchall())


def test_wu2_five_mailboxes_stay_inside_the_band_for_their_day(pg):
    ids = pool(pg, 5, day=2)                                       # day 2 -> 4-6 per mailbox
    whole_day(pg)
    assert all(4 <= n <= 6 for n in per_sender(pg).values()) and set(per_sender(pg)) == set(ids)


def test_wu2_pair_cap_keeps_a_five_mailbox_pool_at_most_12_a_day_even_in_the_top_band(pg):
    pool(pg, 5, day=13)                                            # band wants 20-25, the pair cap says 4 peers x 3
    whole_day(pg)
    assert max(per_sender(pg).values()) <= 12
    pairs = pg.execute("SELECT max(c) FROM (SELECT count(*) c FROM warmup_sends WHERE kind = 'FRESH' GROUP BY sender_id, peer_sender_id) t").fetchone()[0]
    assert 2 <= pairs <= 3


def test_wu2_a_bigger_pool_reaches_the_20_to_25_band_with_no_code_change(pg):
    pool(pg, 12, day=13)
    whole_day(pg)
    assert all(20 <= n <= 25 for n in per_sender(pg).values())


def test_wu2_sends_are_spread_over_the_day_one_or_two_per_tick(pg):
    pool(pg, 3, day=5)
    rng, per_tick = random.Random(2), []
    for k in range(48):
        before = sum(per_sender(pg).values())
        warmup.warm_tick(pg, lambda s, m: None, DAY + timedelta(minutes=30 * k), rng, ENV)
        per_tick.append(sum(per_sender(pg).values()) - before)
    assert max(per_tick) <= 2 * 3 and sum(1 for n in per_tick if n) >= 8      # many ticks, never a burst
    assert all(n == 0 for n in per_tick[:8]) and all(n == 0 for n in per_tick[-4:])   # nothing before 04:00 or after 22:00 UTC


def test_wu2_a_mailbox_with_recent_spam_holds_its_day_and_sends_the_minimum(pg):
    a, b, c, d = pool(pg, 4, day=5)
    pg.execute("UPDATE sender_accounts SET last_warmup_utc_date = NULL")
    pg.execute("INSERT INTO seed_placement_logs (sender_id, domain, placement, tested_at_utc) VALUES (%s, 'x.example', 'SPAM', %s)",
               (a, DAY - timedelta(hours=5)))
    whole_day(pg)
    sent = per_sender(pg)
    assert sent[a] <= warmup_plan.RECOVERY_PER_DAY[1] and sent[b] >= 6
    days = dict(pg.execute("SELECT id, warmup_day FROM sender_accounts").fetchall())
    assert days[a] == 6 and days[b] == 6                           # PR #50: a held day still counts; it sends only the recovery quota


def test_wu1_due_replies_drain_even_when_the_fresh_quota_is_used_up(pg):
    sender_kit.flags(pg, dry="false", send="true")
    a, b = pool(pg, 2, day=2)
    now = DAY + timedelta(hours=23)                                # outside the fresh-send window: quota is 0
    yes, _ = mids(1)
    pg.execute("INSERT INTO warmup_reply_queue (replier_sender_id, to_email, orig_message_id, orig_subject, reply_after) "
               "VALUES (%s, 'm0@gmail.com', %s, 'next steps', %s)", (b, yes[0], now - timedelta(minutes=1)))
    smtp = FakeSMTPServer()
    out = recovery_warmup.run(Tracker(pg), now=now, key=sender_kit.KEY, env=ENV, smtp_factory=smtp, rng=random.Random(1),
                              sleep=lambda s: None, imap_factory=NOIMAP)
    assert out["warmup"]["sent"] == 0 and out["warmup"]["replies"] == 1
    assert [m["In-Reply-To"] for m in smtp.messages] == [yes[0]] and a


def test_wu1_reply_and_followup_shares_are_35_45_and_15_20_percent():
    ids = [f"<m{i}@gmail.com>" for i in range(4000)]
    reply = sum(warmup_reply.wants_reply(m) for m in ids) / 4000
    follow = sum(warmup_reply.wants_followup(m) for m in ids) / 4000
    assert 0.35 <= reply <= 0.45 and 0.15 <= follow <= 0.20


def test_wu1_two_turn_thread_original_sender_sends_one_short_follow_up(pg):
    sender_kit.flags(pg, dry="false", send="true")
    a, b = pool(pg, 2, day=2)
    root = next(m for m in (f"<r{i}@gmail.com>" for i in range(500)) if warmup_reply.wants_reply(m))
    pg.execute("INSERT INTO warmup_reply_queue (replier_sender_id, to_email, orig_message_id, orig_subject, reply_after) "
               "VALUES (%s, 'm0@gmail.com', %s, 'notes', %s)", (b, root, DAY))
    row = warmup_reply.due(pg, DAY + timedelta(hours=1))[0]
    sender = {"email": "m1@gmail.com", "display_name": "Joni Rao"}
    mid = next(m for m in (f"<x{i}@gmail.com>" for i in range(500)) if warmup_reply.wants_followup(m))
    assert warmup_reply.mark_sent(pg, [(row[0], mid)], DAY + timedelta(hours=1), random.Random(3)) == 1
    follow = pg.execute("SELECT replier_sender_id, to_email, orig_message_id, root_message_id, kind FROM warmup_reply_queue "
                        "WHERE kind = 'FOLLOWUP'").fetchone()
    assert follow == (a, "m1@gmail.com", mid, root, "FOLLOWUP")
    msg = warmup_reply.build_reply({"email": "m0@gmail.com", "display_name": "Tanu Roy"}, follow[1], follow[2], "notes",
                                   random.Random(4), ENV, "FOLLOWUP", follow[3])
    assert msg["In-Reply-To"] == mid and msg["References"] == f"{root} {mid}" and sender
    assert {k for (k,) in pg.execute("SELECT kind FROM warmup_sends")} == {"REPLY"}
