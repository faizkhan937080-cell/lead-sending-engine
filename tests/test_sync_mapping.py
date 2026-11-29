from datetime import datetime, timedelta, timezone

import pytest

from sync import sheet_mapping as sm
from tests.helpers import HEADERS, make_row

NOW = datetime(2026, 11, 29, tzinfo=timezone.utc)


def test_mapping_is_by_header_name_not_position():
    shuffled = list(reversed(HEADERS))
    values = list(reversed(make_row(Full_Name="Zed Zee", Email="Zed@Zee.example",
                                    Website_Domain="zee.example")))
    lead = sm.map_row(shuffled, values)
    assert lead["full_name"] == "Zed Zee" and lead["email_lower"] == "zed@zee.example"
    assert lead["company_domain"] == "zee.example" and lead["role_title"] == "CMO"


def test_extra_and_unknown_columns_do_not_shift_data():
    headers = ["Brand New Column", *HEADERS, "Notes"]
    lead = sm.map_row(headers, ["junk", *make_row(), "more junk"])
    assert lead["email_lower"] == "jane@acme.example" and lead["full_name"] == "Jane Doe"


def test_header_spelling_variants():
    assert sm.normalize_header(" Website Domain ") == "website_domain"
    assert sm.normalize_header("Email-Status") == "email_status"
    lead = sm.map_row(["WEBSITE DOMAIN", "email", "Email Source", "Email Status"],
                      ["acme.example", "a@acme.example", "Scraped_Direct", "Verified"])
    assert lead["company_domain"] == "acme.example"


def test_other_extra_info_is_parsed_into_columns():
    lead = sm.map_row(HEADERS, make_row())
    assert lead["state_or_city"] == "TX" and lead["mx_hint"] == "google"
    assert "MetaPixel=Y" in lead["audit_fact"] and "CAPI=N" in lead["audit_fact"]
    assert "SpeedMs=2100" in lead["audit_fact"]


@pytest.mark.parametrize("text,expected", [
    ("Region=CA|MX=google", {"Region": "CA", "MX": "google"}),
    ("region = NY | speedms=900", {"Region": "NY", "SpeedMs": "900"}),
    ("SpeedMs=fast", {}), ("Random=1|junk", {}), ("", {}), (None, {}),
    ("MetaPixel=Y|CAPI=Y", {"MetaPixel": "Y", "CAPI": "Y"})])
def test_parse_extra(text, expected):
    assert sm.parse_extra(text) == expected


@pytest.mark.parametrize("source,status,tier", [
    ("Scraped_Direct", "Verified_SMTP_Safe", sm.TIER_1), ("", "Verified", sm.TIER_1),
    ("Pattern_Guess", "Verified", sm.TIER_2), ("Pattern", "", sm.TIER_2),
    ("Scraped_Direct", "Catch_All", sm.TIER_3), ("", "accept-all", sm.TIER_3),
    ("Scraped_Direct", "Unverified", None), ("Direct", "Invalid", None), ("Direct", "Risky", None),
    ("", "", None), ("Mystery", "Mystery", None)])
def test_map_tier_most_cautious_signal_wins(source, status, tier):
    assert sm.map_tier(source, status) == tier


def test_fingerprint_same_human_same_company():
    a = sm.compute_fingerprint("Jane  Doe", "Acme.Example")
    assert a == sm.compute_fingerprint("jane doe", "@acme.example") == sm.compute_fingerprint("Jane-Doe", "acme.example")
    assert a != sm.compute_fingerprint("Jane Doe", "other.example")
    assert sm.compute_fingerprint("", "acme.example") is None and sm.compute_fingerprint("A", "") is None


@pytest.mark.parametrize("email,reason", [
    ("", "missing email"), ("not-an-email", "invalid email format"), ("a@b", "invalid email format")])
def test_bad_rows_raise_without_leaking_data(email, reason):
    with pytest.raises(sm.RowError) as err:
        sm.map_row(HEADERS, make_row(Email=email))
    assert str(err.value) == reason


def test_unverified_row_is_rejected_and_message_has_no_pii():
    with pytest.raises(sm.RowError) as err:
        sm.map_row(HEADERS, make_row(Email_Status="Unverified", Full_Name="Secret Person"))
    assert "Secret" not in str(err.value) and "acme" not in str(err.value)


def test_country_and_score_normalization():
    lead = sm.map_row(HEADERS, make_row(Location_Country="India", Lead_Score="abc"))
    assert lead["country_iso2"] == "IN" and lead["lead_score"] == 0
    assert sm.map_row(HEADERS, make_row(Location_Country="Canada"))["country_iso2"] == "CA"


def test_stale_after_twenty_one_days():
    fresh, old = NOW - timedelta(days=21), NOW - timedelta(days=22)
    assert sm.is_stale(fresh, NOW) is False and sm.is_stale(old, NOW) is True
    assert sm.is_stale(None, NOW) is False
    assert sm.initial_status(old, NOW) == "STALE_REVERIFY_REQUIRED" and sm.initial_status(fresh, NOW) == "NEW"


def test_timestamp_parsing():
    assert sm.parse_timestamp("2026-11-01T10:00:00Z").tzinfo is not None
    assert sm.parse_timestamp("2026-11-01").tzinfo == timezone.utc
    assert sm.parse_timestamp("garbage") is None


def test_email_of_reads_by_name():
    assert sm.email_of(HEADERS, make_row(Email=" Jane@Acme.Example ")) == "jane@acme.example"
    assert sm.email_of(["x"], ["1"]) is None
