import random
from collections import Counter

from analytics import copy_brain as cb
from tests.helpers import add_lead, add_sender
from tests.inbox_kit import one, sent


def stat(sent=100, positive=0, optouts=0, status="ACTIVE", usd=0):
    rate = round(100.0 * positive / sent, 2) if sent else 0.0
    return {"sent": sent, "positive": positive, "optouts": optouts, "rate": rate, "pipeline_usd": usd, "status": status}


def test_b6_ranked_strictly_by_positive_reply_rate_with_min_30_sends():
    stats = {"a": stat(100, 5), "b": stat(50, 5), "c": stat(29, 29), "d": stat(40, 1)}
    assert cb.ranked(stats) == ["b", "a", "d"]                      # c has too few sends, however good it looks


def test_b6_ties_prefer_more_sends_then_name():
    assert cb.ranked({"x": stat(40, 4), "y": stat(80, 8), "w": stat(80, 8)}) == ["w", "y", "x"]


def test_b6_retired_angles_never_rank_or_get_picked():
    stats = {"a": stat(100, 9, status="RETIRED"), "b": stat(100, 2)}
    assert cb.ranked(stats) == ["b"]
    rng = random.Random(1)
    assert {cb.choose_angle(stats, ["a", "b", "c"], rng) for _ in range(200)} <= {"b", "c"}


def test_b6_auto_retire_above_three_percent_optout():
    assert cb.status_for(100, 4) == "RETIRED"
    assert cb.status_for(100, 3) == "ACTIVE"                        # exactly 3% is not "above"
    assert cb.status_for(20, 20) == "ACTIVE"                        # too few sends to judge


def test_c7_weights_are_roughly_70_winner_20_variation_10_explore():
    stats = {"win": stat(100, 20), "var1": stat(100, 5), "var2": stat(100, 4), "new": stat(5, 0)}
    rng, n = random.Random(42), 6000
    got = Counter(cb.choose_angle(stats, list(stats), rng) for _ in range(n))
    assert abs(got["win"] / n - 0.70) < 0.03
    assert abs((got["var1"] + got["var2"]) / n - 0.20) < 0.03
    assert abs(got["new"] / n - 0.10) < 0.03


def test_choose_angle_renormalises_when_a_group_is_empty():
    assert cb.choose_angle({}, ["a"], random.Random(1)) == "a"
    assert cb.choose_angle({}, [], random.Random(1)) is None
    only_winner = {"w": stat(100, 10)}
    assert cb.choose_angle(only_winner, ["w"], random.Random(1)) == "w"


def history(pg, angle, n, replies=0, optouts=0, deal=None, industry="SaaS"):
    sid = pg.execute("SELECT id FROM sender_accounts LIMIT 1").fetchone()
    sid = sid[0] if sid else add_sender(pg, "faiz@gmail.example")
    for i in range(n):
        lid = add_lead(pg, f"{angle}{i}@co{i}.example", industry_tag=industry, country_iso2="US",
                       status="UNSUBSCRIBED" if i < optouts else "REPLIED" if i < optouts + replies else "CONTACTED")
        sent(pg, sid, lid, 1, f"<{angle}{i}@gmail.example>", "Hi", copy_angle_id=angle)
        if optouts <= i < optouts + replies:
            pg.execute("INSERT INTO approval_queue (lead_id, intent_class, status) VALUES (%s, 'POSITIVE', 'SENT')", (lid,))
    if deal:
        pg.execute("UPDATE leads SET deal_stage = 'PROPOSAL', deal_value_usd = %s WHERE email_lower LIKE %s",
                   (deal, f"{angle}0@%"))


def test_refresh_rebuilds_stats_from_history_and_attributes_revenue(pg):
    history(pg, "speed", 40, replies=4, deal=5000)
    history(pg, "tracking", 40, replies=1, optouts=1)
    assert cb.refresh(pg, "agency_self") == 2
    assert cb.refresh(pg, "agency_self") == 2                       # idempotent: no duplicate rows
    stats = cb.by_angle(pg, "agency_self")
    assert stats["speed"]["sent"] == 40 and stats["speed"]["positive"] == 4 and stats["speed"]["rate"] == 10.0
    assert stats["speed"]["pipeline_usd"] == 5000 and stats["tracking"]["optouts"] == 1
    assert cb.ranked(stats) == ["speed", "tracking"]


def test_refresh_keeps_industry_level_revenue_and_retires_a_noisy_angle(pg):
    history(pg, "default", 40, optouts=3, industry="Retail")
    cb.refresh(pg, "agency_self")
    assert one(pg, "SELECT status FROM copy_brain_stats WHERE industry_tag = 'Retail'") == "RETIRED"
    assert cb.by_angle(pg, "agency_self")["default"]["status"] == "RETIRED"


def test_angles_without_an_id_are_ignored(pg):
    sid = add_sender(pg, "faiz@gmail.example")
    lid = add_lead(pg, "a@co.example")
    sent(pg, sid, lid, 1, "<x@gmail.example>", "Hi")
    assert cb.refresh(pg, "agency_self") == 0
