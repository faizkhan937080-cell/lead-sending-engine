import random
from collections import Counter

import pytest

from copy_engine import composer, footers, offers, schedule, spintax, templates
from copy_engine.composer import compose

LEAD = {"email_lower": "jane@acme.example", "full_name": "Dr. JANE DOE", "company_name": "ACME {Inc} Pvt Ltd",
        "audit_fact": "Homepage has no clear call to action [MetaPixel=Y|CAPI=N|SpeedMs=2100]",
        "signal_category": "Hiring", "country_iso2": "US", "lead_score": 70, "industry_tag": "SaaS"}


def test_stage_order_sanitize_then_spintax_then_guard(monkeypatch):
    calls = []
    for mod, name in ((composer.sanitizer, "sanitize_lead"), (composer.spintax, "render"),
                      (composer.render_guard, "check")):
        real = getattr(mod, name)
        monkeypatch.setattr(mod, name, lambda *a, _r=real, _n=name, **k: (calls.append(_n), _r(*a, **k))[1])
    compose(LEAD, 1, "Faiz")
    assert calls[0] == "sanitize_lead" and calls[-1] == "check" and "render" in calls[1:-1]


def test_stray_braces_in_scraped_fields_never_become_spintax_or_leak():
    lead = {**LEAD, "company_name": "Ac{me|You}", "full_name": "{Jane|Bob} Doe",
            "audit_fact": "Slow {a|b} page [SpeedMs=2500]"}
    for seed in range(40):
        draft = compose(lead, 1, "Faiz", seed=seed)
        assert draft.ok, draft.errors
        assert "{" not in draft.text and "}" not in draft.text and "|" not in draft.text


def test_spintax_nested_and_deterministic():
    rng = random.Random(1)
    assert spintax.resolve("{a|{b|c}|d}", rng) in {"a", "b", "c", "d"}
    assert spintax.render("{x|y} %n%", {"n": "1"}, seed=5) == spintax.render("{x|y} %n%", {"n": "1"}, seed=5)
    assert spintax.resolve("{unclosed", random.Random(0)) == "{unclosed"
    assert spintax.substitute("%a% %b%", {"a": "1"}) == "1 %b%"


def test_values_are_not_spintax_interpreted():
    assert spintax.render("%v%", {"v": "{a|b}"}, seed=1) == "{a|b}"


def test_leftover_braces_in_a_broken_prewritten_template_hit_the_guard():
    draft = compose(LEAD, 1, "Faiz", mode="SHEET_CLAUDE", prewritten={"body": "Broken {oops and more words"})
    assert not draft.ok and "LEFTOVER_PLACEHOLDER" in draft.errors


def test_email_1_is_clean_plain_english():
    draft = compose(LEAD, 1, "Faiz")
    assert draft.ok and draft.body.startswith("Hi Jane,")
    assert 40 <= len(draft.body.split()) <= 85
    first12 = " ".join(draft.body.split()[2:14])
    assert "ACME" in first12 or "Acme" in first12                          # F1: concrete observation first
    assert "=" not in draft.text and "CAPI=N" not in draft.text
    assert not draft.subject.lower().startswith("re:")


def test_every_variant_of_every_touch_passes_the_guard_and_word_window():
    seen, bad, words = Counter(), Counter(), []
    for country in ("US", "IN", "UK"):
        for i in range(150):
            lead = {**LEAD, "country_iso2": country, "email_lower": f"p{i}@c{i}.example", "lead_score": 90}
            for touch in (1, 2, 3, 4):
                d = compose(lead, touch, "Faiz", first_subject="site tracking")
                seen[touch] += 1
                bad.update(d.errors)
                words.append(len(d.body.split()))
    assert bad == Counter() and min(words) >= 40 and max(words) <= 85


@pytest.mark.parametrize("fact,flags_case", [("", {"SpeedMs": "900"}), (None, {})])
def test_leads_with_no_observation_still_get_a_valid_email(fact, flags_case):
    lead = {**LEAD, "audit_fact": fact, "signal_category": "", "company_name": "Acme"}
    assert compose(lead, 1, "Faiz").ok


def test_missing_name_and_company_fall_back_to_hi_there():
    lead = {**LEAD, "full_name": "Info Team", "company_name": None}
    d = compose(lead, 1, "Faiz")
    assert d.ok and d.body.startswith("Hi there,")
    assert compose({**LEAD, "full_name": "Sales", "company_name": "Acme Ltd"}, 1, "Faiz").body.startswith("Hi Acme team,")


def test_tone_pools_differ_for_india():
    us = {compose({**LEAD, "email_lower": f"a{i}@x.example"}, 1, "Faiz").body.splitlines()[-1] for i in range(30)}
    india = {compose({**LEAD, "country_iso2": "IN", "email_lower": f"a{i}@x.example"}, 1, "Faiz").body.splitlines()[-2]
             for i in range(30)}
    assert templates.tone_for("IN") == "INDIA" and templates.tone_for("UK") == "US_UK"
    assert any("Warm" in s or "Kind" in s or "Thanks and" in s for s in india)
    assert not any("Warm" in s for s in us)


def test_ip4_one_signal_one_offer():
    speed = compose({**LEAD, "audit_fact": "[SpeedMs=2500]", "signal_category": ""}, 1, "Faiz", seed=3)
    assert "speed it up" in speed.body or "fixes" in speed.body
    pixel = compose({**LEAD, "audit_fact": "[MetaPixel=N]"}, 1, "Faiz", seed=3)
    assert "tracking gap" in pixel.body
    hiring = compose({**LEAD, "audit_fact": "", "signal_category": "Hiring", "evidence_snippet": "We are hiring a CMO"},
                     1, "Faiz", seed=3)
    assert "while you hire" in hiring.body
    assert offers.offer_text("nope") == offers.OFFERS["default"]


def test_proof_comes_only_from_verified_case_studies():
    studies = {"saas": [{"peer": "a SaaS team in Austin", "result": "cut cost per lead by 28 percent", "verified": True},
                        {"peer": "Fake Corp", "result": "grew 900 percent", "verified": False}]}
    d = compose(LEAD, 1, "Faiz", studies=studies)
    assert "We helped a SaaS team in Austin cut cost per lead by 28 percent." in d.body
    assert "Fake Corp" not in d.body and "900" not in d.body


def test_no_case_study_means_honest_public_info_line(tmp_path):
    for studies in (None, {}, {"saas": []}, {"saas": [{"peer": "x", "result": "y"}]}, {"other": []}):
        d = compose(LEAD, 1, "Faiz", studies=studies)
        assert "your site, so there is nothing to set up" in d.body and "We helped" not in d.body
    assert offers.load_case_studies({"CASE_STUDIES_PATH": str(tmp_path / "nope.json")}) == {}
    bad = tmp_path / "bad.json"
    bad.write_text("not json")
    assert offers.load_case_studies({"CASE_STUDIES_PATH": str(bad)}) == {}
    good = tmp_path / "ok.json"
    good.write_text('{"saas": []}')
    assert offers.load_case_studies({"CASE_STUDIES_PATH": str(good)}) == {"saas": []}
