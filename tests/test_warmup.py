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


def test_ramp_bands_follow_the_free_gmail_safe_plan():
    from engine import warmup_plan
    for day, lo, hi in ((1, 4, 6), (3, 4, 6), (4, 8, 12), (7, 8, 12), (8, 14, 18), (11, 14, 18), (12, 20, 25), (40, 20, 25)):
        assert all(lo <= warmup_plan.daily_target(day, sid, "2026-03-10") <= hi for sid in range(1, 30))


def checks(pg, sid, n, days, spam=0):
    """n live placement checks spread evenly over `days` days, the first `spam` of the latest ones SPAM."""
    for i in range(n):
        placement = "SPAM" if i >= n - spam else "PRIMARY"
        pg.execute("INSERT INTO seed_placement_logs (sender_id, domain, placement, tested_at_utc) "
                   "VALUES (%s, 'x.example', %s, %s)", (sid, placement, NOW - timedelta(days=days * (n - 1 - i) / (n - 1))))


def test_peers_stay_inside_their_geo_pool():
    senders = [{"id": 1, "geo_pool": "US"}, {"id": 2, "geo_pool": "US"}, {"id": 3, "geo_pool": "IN"},
               {"id": 4, "geo_pool": "US"}]
    pairs = {(a["id"], b["id"]) for a, b in warmup.peers_for(senders)}
    assert pairs == {(1, 2), (2, 4), (4, 1)}                      # lonely IN sender has no peer


def test_warm_tick_sends_tokened_messages_and_advances_days(pg):
    add_sender(pg, "one@gmail.com", status="INCUBATION")
    two = add_sender(pg, "two@gmail.com", status="WARMUP", warmup_day=13)
    checks(pg, two, 12, 15)
    sent = []
    done = warmup.warm_tick(pg, lambda s, m: sent.append((s["email"], m)), NOW, env=ENV)
    assert 2 <= done["sent"] == len(sent) <= 4 and done["graduated"] == 1
    for who, msg in sent:
        assert msg.get_content_type() == "text/plain" and msg["Message-ID"].endswith(who.split("@")[1] + ">")
        assert warmup.is_warmup_message(msg["Message-ID"], msg[warmup.TOKEN_HEADER], ENV)
        assert msg["X-Mailer"] is None and msg["List-Unsubscribe"] is None
    states = dict(pg.execute("SELECT email, status || ':' || warmup_day FROM sender_accounts").fetchall())
    assert states == {"one@gmail.com": "WARMUP:1", "two@gmail.com": "ACTIVE:14"}


def test_the_day_counter_moves_once_per_utc_day_however_many_ticks_run(pg):
    add_sender(pg, "one@gmail.com", status="WARMUP")
    add_sender(pg, "two@gmail.com", status="WARMUP")
    sent = [warmup.warm_tick(pg, lambda s, m: None, NOW + timedelta(minutes=m), env=ENV)["sent"] for m in (0, 30, 60)]
    assert sent[0] > 0 and sum(sent) > sent[0]                        # a day is spread over many ticks
    assert {d for (d,) in pg.execute("SELECT warmup_day FROM sender_accounts")} == {1}
    warmup.warm_tick(pg, lambda s, m: None, NOW + timedelta(days=1), env=ENV)
    assert {d for (d,) in pg.execute("SELECT warmup_day FROM sender_accounts")} == {2}


def test_always_on_one_to_one_for_active_senders(pg):
    add_sender(pg, "one@gmail.com", status="ACTIVE")
    add_sender(pg, "two@gmail.com", status="ACTIVE")
    sent = []
    for minutes in range(0, 600, 30):                     # a long day of ticks never exceeds the always-on quota
        warmup.warm_tick(pg, lambda s, m: sent.append(1), NOW + timedelta(minutes=minutes), env=ENV)
    assert len(sent) == 2 * warmup.ALWAYS_ON_PER_DAY


def test_paused_senders_do_not_warm(pg):
    add_sender(pg, "one@gmail.com", status="AUTH_PAUSED")
    add_sender(pg, "two@gmail.com", status="THROTTLE_COOLDOWN")
    assert warmup.warm_tick(pg, lambda s, m: None, NOW, env=ENV)["sent"] == 0


def graduate(pg, after_days=0, **kw):
    sid = add_sender(pg, "one@gmail.com", status="WARMUP", warmup_day=kw.pop("day", 14))
    add_sender(pg, "two@gmail.com", status="WARMUP", warmup_day=2)
    if kw:
        checks(pg, sid, **kw)
    warmup.warm_tick(pg, lambda s, m: None, NOW + timedelta(days=after_days), env=ENV)
    return pg.execute("SELECT status FROM sender_accounts WHERE id = %s", (sid,)).fetchone()[0]


def test_no_placement_data_never_graduates_even_after_day_21(pg):
    assert graduate(pg, day=40) == "WARMUP"


def test_too_few_checks_or_too_short_a_span_keep_warmup(pg):
    assert graduate(pg, n=9, days=20) == "WARMUP"


def test_checks_squeezed_into_a_few_days_keep_warmup(pg):
    assert graduate(pg, n=12, days=5) == "WARMUP"


def test_inbox_share_below_95_percent_keeps_warmup(pg):
    assert graduate(pg, n=20, days=20, spam=2) == "WARMUP"


def test_enough_real_checks_and_95_percent_inbox_graduates(pg):
    assert graduate(pg, after_days=5, n=20, days=20, spam=1) == "ACTIVE"      # spam older than 3 days no longer holds the ramp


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


def test_a_held_day_still_counts_as_a_day_but_never_graduates(pg):
    """PR #50: a recent SPAM placement holds the mailbox at the recovery quota, yet the day counter keeps moving."""
    add_sender(pg, "one@gmail.com", status="WARMUP", warmup_day=3)
    two = add_sender(pg, "two@gmail.com", status="WARMUP", warmup_day=13)
    checks(pg, two, 12, 15)
    pg.execute("INSERT INTO seed_placement_logs (sender_id, domain, placement, tested_at_utc) "
               "SELECT id, 'x.example', 'SPAM', %s FROM sender_accounts WHERE email = 'one@gmail.com'", (NOW,))
    warmup.warm_tick(pg, lambda s, m: None, NOW, env=ENV)
    states = dict(pg.execute("SELECT email, status || ':' || warmup_day FROM sender_accounts").fetchall())
    assert states["one@gmail.com"] == "WARMUP:4"
