import uuid
from datetime import datetime, timedelta, timezone

import pytest

from engine import incubation, seed_test, warmup
from tests.helpers import add_sender

ENV = {"WARMUP_HMAC_KEY": "unit-test-key"}
NOW = datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc)


def test_x14_token_is_an_hmac_of_the_message_id():
    token = warmup.warmup_token("<a@gmail.com>", ENV)
    assert len(token) == 32 and token == warmup.warmup_token("<a@gmail.com>", ENV)
    assert warmup.is_warmup_message("<a@gmail.com>", token, ENV)
    assert not warmup.is_warmup_message("<b@gmail.com>", token, ENV)
    assert not warmup.is_warmup_message("<a@gmail.com>", "x" * 32, ENV)
    assert not warmup.is_warmup_message("<a@gmail.com>", None, ENV)
    assert not warmup.is_warmup_message("<a@gmail.com>", token, {"WARMUP_HMAC_KEY": "other"})
    with pytest.raises(RuntimeError):
        warmup.warmup_token("<a@gmail.com>", {})


def test_volume_and_graduation_rules():
    assert [warmup.daily_volume(d) for d in (0, 1, 5, 40)] == [2, 3, 7, 20]
    assert warmup.should_graduate(14, 0, 0) and warmup.should_graduate(14, 1, 5)
    assert not warmup.should_graduate(13, 0, 5) and not warmup.should_graduate(14, 3, 5)
    assert warmup.should_graduate(21, 5, 5) and not warmup.should_graduate(20, 5, 5)


def test_peers_stay_inside_their_geo_pool():
    senders = [{"id": 1, "geo_pool": "US"}, {"id": 2, "geo_pool": "US"}, {"id": 3, "geo_pool": "IN"},
               {"id": 4, "geo_pool": "US"}]
    pairs = {(a["id"], b["id"]) for a, b in warmup.peers_for(senders)}
    assert pairs == {(1, 2), (2, 4), (4, 1)}                      # lonely IN sender has no peer


def test_warm_round_sends_tokened_messages_and_advances_days(pg):
    add_sender(pg, "one@gmail.com", status="INCUBATION")
    add_sender(pg, "two@gmail.com", status="WARMUP", warmup_day=13)
    sent = []
    done = warmup.warm_round(pg, lambda s, m: sent.append((s["email"], m)), NOW, env=ENV)
    assert done["sent"] == warmup.daily_volume(0) + warmup.daily_volume(13) and done["graduated"] == 1
    for who, msg in sent:
        assert msg.get_content_type() == "text/plain" and msg["Message-ID"].endswith(who.split("@")[1] + ">")
        assert warmup.is_warmup_message(msg["Message-ID"], msg[warmup.TOKEN_HEADER], ENV)
        assert msg["X-Mailer"] is None and msg["List-Unsubscribe"] is None
    states = dict(pg.execute("SELECT email, status || ':' || warmup_day FROM sender_accounts").fetchall())
    assert states == {"one@gmail.com": "WARMUP:1", "two@gmail.com": "ACTIVE:14"}


def test_warm_round_runs_once_per_utc_day(pg):
    add_sender(pg, "one@gmail.com", status="WARMUP")
    add_sender(pg, "two@gmail.com", status="WARMUP")
    first = warmup.warm_round(pg, lambda s, m: None, NOW, env=ENV)
    assert first["sent"] > 0 and warmup.warm_round(pg, lambda s, m: None, NOW, env=ENV)["sent"] == 0
    assert warmup.warm_round(pg, lambda s, m: None, NOW + timedelta(days=1), env=ENV)["sent"] > 0


def test_always_on_one_to_one_for_active_senders(pg):
    add_sender(pg, "one@gmail.com", status="ACTIVE")
    add_sender(pg, "two@gmail.com", status="ACTIVE")
    sent = []
    done = warmup.warm_round(pg, lambda s, m: sent.append(1), NOW, env=ENV)
    assert done["sent"] == 2 * warmup.ALWAYS_ON_PER_DAY and done["graduated"] == 0


def test_paused_senders_do_not_warm(pg):
    add_sender(pg, "one@gmail.com", status="AUTH_PAUSED")
    add_sender(pg, "two@gmail.com", status="THROTTLE_COOLDOWN")
    assert warmup.warm_round(pg, lambda s, m: None, NOW, env=ENV)["sent"] == 0


def test_bad_seed_results_hold_back_graduation(pg):
    one = add_sender(pg, "one@gmail.com", status="WARMUP", warmup_day=14)
    add_sender(pg, "two@gmail.com", status="WARMUP", warmup_day=2)
    for placement in ("SPAM", "SPAM", "PRIMARY"):
        seed_test.record_placement(pg, one, "seed.example", placement)
    warmup.warm_round(pg, lambda s, m: None, NOW, env=ENV)
    assert pg.execute("SELECT status FROM sender_accounts WHERE id = %s", (one,)).fetchone()[0] == "WARMUP"


def test_sd14_seed_logger_and_classifier(pg):
    sid = add_sender(pg, "one@gmail.com")
    for placement in ("PRIMARY", "PROMOTIONS", "SPAM", "SPAM"):
        seed_test.record_placement(pg, sid, "Seed.Example", placement)
    assert seed_test.spam_share(pg, sid) == (2, 4) and seed_test.spam_share(pg, sid, 1) == (1, 1)
    assert pg.execute("SELECT DISTINCT domain FROM seed_placement_logs").fetchone()[0] == "seed.example"
    with pytest.raises(ValueError):
        seed_test.record_placement(pg, sid, "x.example", "INBOX")
    assert seed_test.classify_folder("INBOX") == "PRIMARY"
    assert seed_test.classify_folder("[Gmail]/Spam") == "SPAM" and seed_test.classify_folder("Junk") == "SPAM"
    assert seed_test.classify_folder("INBOX", "CATEGORY_PROMOTIONS") == "PROMOTIONS"
