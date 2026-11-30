"""PR #11: SD12 subsequence sending and the exact L6 reason on COPY_ERROR rows."""
import random
from collections import Counter
from datetime import timedelta

from copy_engine import subseq
from copy_engine.composer import compose
from engine import dispatch, outbox, selector
from tests.helpers import add_lead
from tests.inbox_kit import NOW, one, world

LEAD = {"email_lower": "jane@acme.example", "full_name": "Jane Doe", "company_name": "Acme",
        "audit_fact": "Homepage has no clear call to action", "signal_category": "Hiring",
        "country_iso2": "US", "lead_score": 70, "industry_tag": "SaaS"}


def test_every_subsequence_text_passes_the_render_guard():
    for touch in subseq.TEXTS:
        for seed in range(30):
            draft = compose(LEAD, touch, "Faiz", first_subject="Quick question", seed=seed)
            assert draft.ok, (touch, seed, draft.errors)
            assert draft.subject == "Re: Quick question"


def test_cadence_and_touch_numbers():
    lead = {"sequence_step": 3, "subsequence": "PRICING_CHASE", "subsequence_step": 0}
    assert subseq.touch_of(lead) == 211 and subseq.next_due(lead, NOW) == NOW + timedelta(days=4)
    assert subseq.touch_of({**lead, "subsequence_step": 1}) == 212
    assert subseq.next_due({**lead, "subsequence_step": 1}, NOW) is None
    nurture = {"sequence_step": 3, "subsequence": "NURTURE", "subsequence_step": 0}
    assert [subseq.next_due({**nurture, "subsequence_step": i}, NOW) for i in range(3)] == [
        NOW + timedelta(days=30), NOW + timedelta(days=30), None]
    assert subseq.touch_of({"sequence_step": 2, "subsequence": None}) == 3
    assert subseq.touch_of({"sequence_step": 2, "subsequence": "REFERRAL_HANDOFF"}) == 3


def test_reason_text_is_codes_only():
    assert outbox.reason_text(["SPAM_WORD", "WORD_COUNT"], 2) == "spam_word,word_count"
    assert outbox.reason_text(["LINK_OR_HTML"], 1) == "link_in_email_1"
    assert outbox.reason_text(["LINK_OR_HTML"], 2) == "link_or_html" and outbox.reason_text([], 1) == ""


def test_selector_picks_only_due_subsequence_leads_of_the_same_sender(pg):
    sid, (lid,) = world(pg)
    pg.execute("UPDATE leads SET status = 'REPLIED', next_send_at_utc = NULL, subsequence = 'PRICING_CHASE', "
               "subsequence_due_utc = %s WHERE id = %s", (NOW + timedelta(days=1), lid))
    assert selector.select_candidates(pg, "agency_self", sid, True, NOW) == []
    late = selector.select_candidates(pg, "agency_self", sid, True, NOW + timedelta(days=2))
    assert [(r["id"], r["subsequence"], r["subsequence_step"]) for r in late] == [(lid, "PRICING_CHASE", 0)]
    pg.execute("UPDATE leads SET subsequence = 'REFERRAL_HANDOFF' WHERE id = %s", (lid,))
    assert selector.select_candidates(pg, "agency_self", sid, True, NOW + timedelta(days=2)) == []
    pg.execute("UPDATE leads SET subsequence = 'NURTURE', status = 'UNSUBSCRIBED' WHERE id = %s", (lid,))
    assert selector.select_candidates(pg, "agency_self", sid, True, NOW + timedelta(days=2)) == []


def test_main_follow_up_is_not_double_booked_while_a_subsequence_runs(pg):
    sid, (lid,) = world(pg)
    pg.execute("UPDATE leads SET next_send_at_utc = %s, subsequence = 'NURTURE', subsequence_due_utc = %s "
               "WHERE id = %s", (NOW - timedelta(hours=1), NOW + timedelta(days=30), lid))
    assert selector.select_candidates(pg, "agency_self", sid, True, NOW) == []


def test_sent_subsequence_email_advances_only_the_subsequence(pg):
    sid, (lid,) = world(pg)
    pg.execute("UPDATE leads SET status = 'REPLIED', subsequence = 'PRICING_CHASE', subsequence_due_utc = %s "
               "WHERE id = %s", (NOW, lid))
    sender = {"id": sid, "tenant_id": "agency_self"}
    for step, touch in ((0, 211), (1, 212)):
        lead = {"id": lid, "lead_score": 70, "sequence_step": 1, "subsequence": "PRICING_CHASE", "subsequence_step": step}
        row = outbox.write_ahead(pg, "agency_self", lid, sid, touch, type("D", (), {"subject": "Re: Quick question",
                                 "text": "x", "angle": ""})(), f"<s{touch}@gmail.example>", NOW.date())
        counts = Counter()
        assert dispatch.record(pg, "sent", sender, lead, row, touch, NOW, random.Random(1), counts) is None
        assert counts["sent"] == 1
    status, step, sub, due, seq = pg.execute("SELECT status, subsequence_step, subsequence, subsequence_due_utc, "
                                             "sequence_step FROM leads").fetchone()
    assert (status, step, sub, due, seq) == ("REPLIED", 2, None, None, 1)


def test_copy_error_row_stores_the_exact_reason_and_retry_clears_it(pg):
    sid, (lid,) = world(pg)
    outbox.mark_copy_error(pg, "agency_self", lid, sid, 2, ["SPAM_WORD", "WORD_COUNT"])
    assert pg.execute("SELECT status, copy_error_reason FROM outreach_messages WHERE touch_number = 2"
                      ).fetchone() == ("COPY_ERROR", "spam_word,word_count")
    outbox.mark_copy_error(pg, "agency_self", lid, sid, 2, ["EMOJI"])
    assert one(pg, "SELECT copy_error_reason FROM outreach_messages WHERE touch_number = 2") == "emoji"
    draft = type("D", (), {"subject": "Re: Quick question", "text": "x", "angle": ""})()
    assert outbox.write_ahead(pg, "agency_self", lid, sid, 2, draft, "<r@gmail.example>", NOW.date())
    assert one(pg, "SELECT copy_error_reason FROM outreach_messages WHERE touch_number = 2") is None
    assert one(pg, "SELECT copy_error_reason FROM outreach_messages WHERE touch_number = 1") is None
