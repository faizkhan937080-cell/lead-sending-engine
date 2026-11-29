"""PR #5 wire: Copy_Brain 70/20/10 picker inside the copy pipeline (B6, IP4)."""
import random
from collections import Counter

from analytics import copy_brain as cb
from copy_engine import offers, sanitizer
from copy_engine.composer import compose
from tests.sender_kit import go, leads, flags
from tests.test_copy_brain import stat

LEAD = {"email_lower": "jane@acme.example", "full_name": "Jane Doe", "company_name": "Acme",
        "audit_fact": "Slow homepage [SpeedMs=4100]", "signal_category": "Hiring", "country_iso2": "US",
        "lead_score": 70, "industry_tag": "SaaS"}


def angles(chooser, n=300, lead=LEAD):
    return Counter(compose({**lead, "email_lower": f"a{i}@x.example"}, 1, "Faiz", chooser=chooser).angle
                   for i in range(n))


def test_eligible_keys_are_the_signal_key_plus_the_generic_markup():
    clean = sanitizer.sanitize_lead(LEAD)
    assert offers.eligible_keys(clean) == ("speed", "default")


def test_without_stats_the_signal_driven_offer_is_unchanged():
    chooser = cb.make_chooser({})
    assert angles(chooser) == angles(None) == Counter({"speed": 300})


def test_winner_gets_about_seventy_percent_and_never_leaves_the_signal_match():
    stats = {"speed": stat(100, 9), "tracking": stat(100, 20), "default": stat(10, 0)}
    got = angles(cb.make_chooser(stats))
    assert set(got) <= {"speed", "default"}                # tracking is the best angle but does not fit this lead
    assert got["speed"] > got["default"] and got["speed"] > 150


def test_retired_angle_is_never_used():
    stats = {"speed": stat(100, 9, status="RETIRED"), "default": stat(100, 3)}
    assert set(angles(cb.make_chooser(stats))) == {"default"}


def test_followups_keep_the_signal_offer():
    chooser = cb.make_chooser({"speed": stat(100, 1), "default": stat(100, 9)})
    assert compose(LEAD, 2, "Faiz", first_subject="hi", chooser=chooser).angle == "speed"


def test_sender_run_uses_the_copy_brain_stats(box):
    pg, sid = box
    pg.execute("INSERT INTO copy_brain_stats (tenant_id, angle_id, sent_count, positive_replies, status) "
               "VALUES ('agency_self', 'default', 100, 20, 'ACTIVE'), ('agency_self', 'speed', 100, 1, 'ACTIVE')")
    leads(pg, 6)
    go(pg, sid)
    used = Counter(r[0] for r in pg.execute("SELECT copy_angle_id FROM outreach_messages").fetchall())
    assert set(used) <= {"speed", "default"} and used["default"] >= 3
