import pytest

from copy_engine import sanitizer as sz


@pytest.mark.parametrize("raw,name", [
    ("Dr. Jane Doe", "Jane"), ("Mr John Smith", "John"), ("CEO Priya Sharma", "Priya"),
    ("JANE DOE", "Jane"), ("jane doe", "Jane"), ("McKenzie Hart", "McKenzie"), ("O'Neil Pat", "O'Neil"),
    ("Priya {x} Sharma", "Priya"), ("Ana-Maria Lopez", "Ana-Maria"), ("Prof. Dr. Raj Patel", "Raj")])
def test_first_name_strips_titles_and_fixes_caps(raw, name):
    assert sz.first_name(raw) == name


@pytest.mark.parametrize("raw", ["Team", "Info", "Admin", "Sales", "Support", "Founders", "Sales Team",
                                 "Acme Support", "CEO", "Dr.", "", None, "J", "123"])
def test_non_human_names_are_rejected(raw):
    assert sz.first_name(raw) is None


def test_greeting_fallbacks():
    assert sz.greeting("Jane", "Acme") == "Hi Jane,"
    assert sz.greeting(None, "Acme") == "Hi Acme team,"
    assert sz.greeting(None, None) == "Hi there,"


@pytest.mark.parametrize("raw,clean", [
    ("ACME SOLUTIONS Pvt. Ltd.", "Acme Solutions"), ("Acme {Inc}", "Acme"), ("Acme.com", None),
    ("Bright|Path Co", "Bright Path"), ("IBM", "IBM"), ("", None), (None, None)])
def test_company_cleaning(raw, clean):
    assert sz.clean_company(raw) == clean


def test_stray_braces_pipes_and_control_chars_are_stripped():
    assert sz.clean_text("a{b}|c\x00d\n  e") == "a b c d e"
    assert "{" not in sz.clean_text("{{{") and "}" not in sz.clean_text("}}}")


def test_flags_are_translated_to_natural_english():
    text, flags = sz.split_facts("Homepage has no clear call to action [MetaPixel=Y|CAPI=N|SpeedMs=2100]")
    assert text == "Homepage has no clear call to action" and flags["SpeedMs"] == "2100"
    seen = dict(sz.humanize("Acme", text, flags))
    assert seen["speed"] == "Acme's site takes about 2.1 seconds to load"
    assert seen["tracking"] == "Acme runs a Meta Pixel but has no server-side (CAPI) tracking"
    assert not any("=" in sentence or "CAPI=N" in sentence for sentence in seen.values())


def test_pixel_missing_and_fast_site():
    seen = sz.humanize("Acme", "", {"MetaPixel": "N", "SpeedMs": "900"})
    assert seen == [("tracking", "Acme has no Meta Pixel installed on the site")]


def test_sanitize_lead_returns_only_safe_fields():
    out = sz.sanitize_lead({"full_name": "Dr. {JANE} DOE", "company_name": "ACME {Inc} Ltd",
                            "audit_fact": "Slow {page} [SpeedMs=3000]", "signal_category": "Hiring",
                            "country_iso2": "in", "lead_score": "90", "evidence_snippet": "We are {hiring}"})
    assert out["greeting"] == "Hi Jane," and out["company"] == "Acme" and out["country"] == "IN"
    assert out["score"] == 90 and out["signal"] == "hiring"
    texts = [out["greeting"], out["company"], out["evidence"], out["signal"],
             *[sentence for _, sentence in out["observations"]]]
    assert not any(ch in t for t in texts for ch in "{}|")
