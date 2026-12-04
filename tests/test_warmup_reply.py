"""PR #24: queued 1-4 h replies, threaded human text, login jitter, nothing sleeps for hours."""
import random
from datetime import datetime, timedelta, timezone

from copy_engine.mime_builder import new_message_id
from engine import warmup, warmup_reply
from engine.jitter import Jitter
from ops import recovery_warmup
from smoke_test.fakes import FakeSMTPServer
from tests import sender_kit
from tests.helpers import Tracker, add_sender

ENV = {"WARMUP_HMAC_KEY": "unit-test-key"}
NOW = datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc)


def NOIMAP(*a, **k):
    raise OSError("no network in tests")


def mids(n):
    out = [new_message_id("a@gmail.com") for _ in range(n * 40)]
    return [m for m in out if warmup_reply.wants_reply(m)][:n], [m for m in out if not warmup_reply.wants_reply(m)][:n]


def test_35_to_45_percent_get_a_reply_and_the_choice_is_stable():
    ids = [f"<warm-{i}@a.example>" for i in range(2000)]          # PR #43: fixed ids, so the share is stable (was flaky)
    share = sum(warmup_reply.wants_reply(m) for m in ids) / 2000
    assert 0.33 < share < 0.47 and all(warmup_reply.wants_reply(m) == warmup_reply.wants_reply(m) for m in ids)


def test_reply_is_queued_1_to_4_hours_ahead_once(pg):
    sid = add_sender(pg, "b@gmail.com")
    yes, no = mids(3)
    hit = lambda m: {"from": "a@gmail.com", "mid": m, "subject": "notes from today"}
    assert warmup_reply.enqueue(pg, sid, hit(yes[0]), NOW, random.Random(1))
    assert not warmup_reply.enqueue(pg, sid, hit(yes[0]), NOW, random.Random(1))      # same mail: once
    assert not warmup_reply.enqueue(pg, sid, hit(no[0]), NOW, random.Random(1))
    after = pg.execute("SELECT reply_after FROM warmup_reply_queue").fetchone()[0]
    assert NOW + timedelta(hours=1) <= after <= NOW + timedelta(hours=4)
    assert warmup_reply.due(pg, NOW + timedelta(minutes=30)) == []
    assert len(warmup_reply.due(pg, NOW + timedelta(hours=4, minutes=1))) == 1


def test_reply_text_is_short_threaded_and_tokened():
    sender = {"email": "b@gmail.com", "display_name": "Joni Rao"}
    msg = warmup_reply.build_reply(sender, "a@gmail.com", "<orig@gmail.com>", "notes from today", random.Random(2), ENV)
    assert msg["Subject"] == "Re: notes from today" and msg["In-Reply-To"] == "<orig@gmail.com>"
    assert msg["References"] == "<orig@gmail.com>"
    assert warmup.is_warmup_message(msg["Message-ID"], msg[warmup.TOKEN_HEADER], ENV)
    assert len(msg.get_content().split("\n\n")[0].split(". ")) <= 4 and msg.get_content().strip().endswith("Joni")


def test_jitter_is_15_to_45_seconds_skips_the_first_login_and_respects_the_budget():
    slept = []
    j = Jitter(slept.append, random.Random(3), budget=70)
    assert j.wait() == 0
    for _ in range(5):
        j.wait()
    assert all(15 <= s <= 45 for s in slept[:-1]) and sum(slept) <= 70 and slept


def test_runner_sends_a_due_reply_once_and_never_sleeps_long(pg):
    sender_kit.flags(pg, dry="false", send="true")
    a = add_sender(pg, "a@gmail.com", status="WARMUP", key=sender_kit.KEY, last_warmup_utc_date=NOW.date())
    b = add_sender(pg, "b@gmail.com", status="WARMUP", key=sender_kit.KEY, last_warmup_utc_date=NOW.date())
    yes, _ = mids(1)
    pg.execute("INSERT INTO warmup_reply_queue (replier_sender_id, to_email, orig_message_id, orig_subject, "
               "reply_after) VALUES (%s, 'a@gmail.com', %s, 'next steps', %s)", (b, yes[0], NOW - timedelta(minutes=1)))
    smtp, slept = FakeSMTPServer(), []
    out = recovery_warmup.run(Tracker(pg), now=NOW, key=sender_kit.KEY, env=ENV, smtp_factory=smtp,
                              rng=random.Random(1), sleep=slept.append, imap_factory=NOIMAP)
    assert out["warmup"]["replies"] == 1 and [m["In-Reply-To"] for m in smtp.messages if m["In-Reply-To"]] == [yes[0]]
    assert pg.execute("SELECT count(*) FROM warmup_reply_queue WHERE sent_at_utc IS NOT NULL").fetchone()[0] == 1
    again = recovery_warmup.run(Tracker(pg), now=NOW, key=sender_kit.KEY, env=ENV, smtp_factory=FakeSMTPServer(),
                                rng=random.Random(1), sleep=slept.append, imap_factory=NOIMAP)
    assert again["warmup"]["replies"] == 0 and max(slept or [0]) <= 45 and a
