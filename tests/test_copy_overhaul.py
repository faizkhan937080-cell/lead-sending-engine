"""PR #19: copy overhaul (CQ2, CQ3, CQ4, CQ6, IP4, C4)."""
import re

from copy_engine import footers, followups, offers, render_guard, sanitizer, subseq, templates
from copy_engine.composer import compose

RAW = "Meta Pixel not visible in page source (GTM present - may load it)"
LEAD = {"email_lower": "j@acme.example", "full_name": "Jane Doe", "company_name": "Acme",
        "audit_fact": RAW, "signal_category": "Hiring", "country_iso2": "US", "lead_score": 90,
        "industry_tag": "saas"}
BANNED = re.compile(r"\bfree\b|quick question|reply with stop|\bguarantee|100%|IT COD LAB|against to", re.I)


def test_cq2_raw_audit_string_never_reaches_the_email():
    for seed in range(30):
        d = compose(LEAD, 1, "Faiz", seed=seed)
        assert d.ok, d.errors
        assert "(" not in d.body and "page source" not in d.body and "may load it" not in d.body
        assert re.search(r"(noticed|spotted) Acme.s site loads GTM without a confirmed browser-to-server Meta CAPI setup", d.body)


def test_ip4_tracking_signal_never_gets_hiring_offer():
    clean = sanitizer.sanitize_lead(LEAD)
    assert clean["signal"] == "hiring"
    assert offers.pick_observation(clean)[2] == "tracking"
    for seed in range(30):
        d = compose(LEAD, 1, "Faiz", seed=seed)
        assert "hire" not in d.body and "hiring" not in d.subject and d.angle == "tracking"


def test_ip4_hiring_fact_still_maps_to_hiring():
    clean = sanitizer.sanitize_lead({**LEAD, "audit_fact": "Acme is hiring three sales reps"})
    assert offers.pick_observation(clean)[2] == "hiring"


def test_cq3_first_touch_subjects_are_short_and_clean():
    for pool in (*templates.SUBJECTS.values(), templates.SUBJECTS_GENERIC):
        for s in pool:
            plain = re.sub(r"[{}]", "", s.split("|")[0]).replace("%company%", "Acme")
            assert 2 <= len(plain.split()) <= 4 and not BANNED.search(plain)
    for seed in range(60):
        d = compose(LEAD, 1, "Faiz", seed=seed)
        assert not BANNED.search(d.subject) and d.subject


def test_cq6_first_touch_is_50_to_75_words_and_no_banned_phrase_anywhere():
    for country in ("US", "IN"):
        for fact in (RAW, "Acme is hiring a rep", "[SpeedMs=2500]", "[MetaPixel=N]"):
            for seed in range(80):
                d = compose({**LEAD, "country_iso2": country, "audit_fact": fact}, 1, "Faiz", seed=seed)
                assert d.ok, d.errors
                assert 50 <= len(d.body.split()) <= 75
                assert not BANNED.search(d.subject + d.text)


def test_followup_and_subsequence_texts_have_no_free_wording():
    for text in (*followups.FOLLOWUPS.values(), *subseq.TEXTS.values(), offers.FREE_AUDIT):
        assert not re.search(r"\bfree\b", text, re.I)
    for touch in (2, 3, 4, 211, 212, 221, 222, 223):
        d = compose(LEAD, touch, "Faiz", first_subject="site tracking", seed=3)
        assert d.ok, (touch, d.errors)


def test_cq4_footers_rotate_and_have_no_reply_stop():
    seen = set()
    for seed in range(200):
        d = compose({**LEAD, "email_lower": f"x{seed}@a.example"}, 1, "Faiz")
        seen.add(d.footer.split("\n\n")[0])
    assert len(seen) >= 6
    for f in footers.OPT_OUTS:
        assert not re.search(r"reply (?:with )?(?:the word )?stop", f, re.I)


def test_c4_consecutive_sends_vary_subject_opening_and_cta():
    drafts = [compose({**LEAD, "email_lower": f"p{i}@a.example"}, 1, "Faiz") for i in range(40)]
    assert len({d.subject for d in drafts}) >= 3
    assert len({d.body.split("\n\n")[1][:25] for d in drafts}) >= 2
    assert len({d.body.strip().split("\n\n")[-2] for d in drafts}) >= 2


def test_brand_typo_fixed_and_linter_blocks_it_not():
    assert footers.DEFAULT_ADDRESS[0].startswith("IT Code Lab")
    assert "IT COD LAB" not in compose(LEAD, 1, "Faiz").footer


def test_linter_blocks_each_banned_phrase_with_copy_error_code():
    d = compose(LEAD, 1, "Faiz")
    for phrase in ("free", "for free", "quick question", "reply with stop", "guarantee", "100%"):
        assert "SPAM_WORD" in render_guard.check(d.subject, d.body + f" {phrase}", d.footer, 1), phrase
    assert "RAW_TECH_PARENTHETICAL" in render_guard.check(d.subject, d.body.replace("Acme", f"Acme ({RAW[-25:]})"), d.footer, 1)
