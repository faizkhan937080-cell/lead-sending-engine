"""PR #5 wire: the scheduled recovery + warm-up runner (ops/recovery_warmup.py)."""
import random

from ops import recovery_warmup
from smoke_test.fakes import FakeSMTPServer
from tests import sender_kit
from tests.helpers import Tracker, add_sender
from tests.inbox_kit import NOW

ENV = {"WARMUP_HMAC_KEY": "unit-test-key"}


def go(pg, smtp):
    return recovery_warmup.run(Tracker(pg), now=NOW, key=sender_kit.KEY, env=ENV, smtp_factory=smtp,
                               rng=random.Random(1), sleep=lambda s: None)


def test_warm_up_is_skipped_while_sending_is_off(pg):
    sender_kit.flags(pg, dry="false", send="false")
    out = go(pg, FakeSMTPServer())
    assert out["warmup"] == "skipped_sending_off" and out["recovery"] == {}


def test_warm_up_waits_for_dry_run_to_be_off(pg):
    sender_kit.flags(pg, dry="true", send="true")
    assert go(pg, FakeSMTPServer())["warmup"] == "skipped_sending_off"


def test_warm_up_mail_is_sent_after_the_db_session_closes(pg):
    sender_kit.flags(pg, dry="false", send="true")
    add_sender(pg, "one@gmail.com", status="INCUBATION", key=sender_kit.KEY)
    add_sender(pg, "two@gmail.com", status="INCUBATION", key=sender_kit.KEY)
    smtp = FakeSMTPServer()
    out = go(pg, smtp)
    assert out["warmup"]["sent"] == len(smtp.messages) > 0 and out["warmup"]["failed"] == 0
    assert all(m["X-Warmup-Token"] for m in smtp.messages)


def test_main_returns_one_on_failure(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("down")
    assert recovery_warmup.main({}, connect_fn=boom) == 1


def test_runner_stores_placement_and_auto_pauses_a_spam_spike(pg):
    from engine import seed_test
    sender_kit.flags(pg, dry="false", send="false")
    sid = add_sender(pg, "spam@gmail.com", status="ACTIVE", key=sender_kit.KEY)
    for i in range(6):
        seed_test.record_placement(pg, sid, "x.example", "SPAM", f"<s{i}@x>")
    out = recovery_warmup.run(Tracker(pg), now=NOW, key=sender_kit.KEY, env=ENV, smtp_factory=None,
                              rng=random.Random(1), sleep=lambda s: None, imap_factory=lambda *a, **k: (_ for _ in ()).throw(OSError()))
    assert out["placement"]["paused"] == 1
    assert pg.execute("SELECT status FROM sender_accounts WHERE id = %s", (sid,)).fetchone()[0] == "AUTO_PAUSED"
