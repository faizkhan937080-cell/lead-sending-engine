import random
from datetime import datetime, timezone

from copy_engine import footers, schedule
from copy_engine.composer import compose
from tests.test_copy_pipeline import LEAD


def test_hybrid_mode_uses_sheet_copy_but_same_guard():
    pre = {"subject": "idea for %company%",
           "body": "%observation%. I can send over %offer% this week at no charge to you at all, and it "
                   "would take me one working day to prepare it properly for your team. Would that help?"}
    d = compose(LEAD, 1, "Faiz", mode="SHEET_CLAUDE", prewritten=pre)
    assert d.ok and d.subject.startswith("idea for Acme") and "site takes about 2.1 seconds" in d.body
    auto = compose(LEAD, 1, "Faiz", mode="SHEET_CLAUDE", prewritten=None)
    assert auto.ok and "your site, so there is nothing to set up" in auto.body                       # no sheet copy: engine writes it
    exclaim = compose(LEAD, 1, "Faiz", mode="SHEET_CLAUDE", prewritten={"body": pre["body"] + "!"})
    assert "EXCLAMATION" in exclaim.errors


def test_followups_thread_subject_and_bare_domain_only_in_email_2():
    first = compose(LEAD, 1, "Faiz")
    two, three, four = (compose(LEAD, t, "Faiz", first_subject=first.subject) for t in (2, 3, 4))
    assert two.subject == three.subject == four.subject == f"Re: {first.subject}"
    assert "itcodlab.com" in two.body and "itcodlab.com" not in three.body + four.body + first.body
    assert "https" not in two.text and "www." not in two.text
    assert not compose(LEAD, 2, "Faiz").ok                              # missing first subject
    assert compose(LEAD, 9, "Faiz").errors == ("UNKNOWN_TOUCH",)


def test_footers_eight_to_ten_variants_and_two_line_address():
    assert 8 <= len(footers.OPT_OUTS) <= 10
    assert footers.address_lines({"BUSINESS_ADDRESS": "One Street|Pune, India|extra"}) == ("One Street", "Pune, India")
    assert footers.address_lines({}) == footers.DEFAULT_ADDRESS
    foot = compose(LEAD, 1, "Faiz").footer.split("\n")
    assert len(foot) == 4 and foot[1] == "" and "Nagpur" in foot[3]
    variants = {compose({**LEAD, "email_lower": f"z{i}@x.example"}, 1, "Faiz").footer.split("\n")[0] for i in range(80)}
    assert len(variants) >= 8
    custom = compose(LEAD, 1, "Faiz", env={"BUSINESS_ADDRESS": "9 Main Rd|Leeds, UK"})
    assert custom.footer.endswith("9 Main Rd\nLeeds, UK")


def test_touch_plan_cq8():
    rng = random.Random(0)
    assert schedule.max_touches(84) == 3 and schedule.max_touches(85) == 4 and schedule.max_touches(None) == 3
    from datetime import datetime, timezone
    t0 = datetime(2026, 3, 10, tzinfo=timezone.utc)
    days = lambda touch, score: (schedule.next_send_at(t0, touch, score, rng) - t0).days
    assert all(days(2, 50) == 3 for _ in range(20))
    assert {days(3, 50) for _ in range(60)} <= {7, 8} and {days(4, 90) for _ in range(60)} <= {12, 13, 14}
    assert schedule.next_send_at(t0, 4, 84, rng) is None and schedule.next_send_at(t0, 5, 99, rng) is None
