import pytest

from safety import country_rules as cr
from safety.freemail import is_free_mail, load_freemail


@pytest.mark.parametrize("raw,code", [
    ("India", "IN"), ("IND", "IN"), ("in", "IN"), (" india ", "IN"),
    ("USA", "US"), ("United States", "US"), ("U.S.A.", "US"), ("us", "US"),
    ("UK", "UK"), ("GB", "UK"), ("gbr", "UK"), ("United Kingdom", "UK"), ("England", "UK"),
    ("Canada", "CA"), ("CAN", "CA"), ("Germany", "DE"), ("UAE", "AE"), ("Switzerland", "CH"),
    ("Austria", "AT"), ("FR", "FR"), ("Atlantis", None), ("", None), (None, None)])
def test_normalize_country(raw, code):
    assert cr.normalize_country(raw) == code


def test_allowlist_is_exactly_us_in_uk():
    assert cr.ALLOWED_COUNTRIES == {"US", "IN", "UK"}


@pytest.mark.parametrize("country", ["US", "India", "GB", "USA", "IND"])
def test_allowed_countries_pass(country):
    assert cr.country_gate(country, "a@corp.example") is None


@pytest.mark.parametrize("country", ["Canada", "DE", "Austria", "CH", "UAE", "France", "", None, "??"])
def test_everything_else_is_held_fail_closed(country):
    assert cr.country_gate(country, "a@corp.example") == cr.HOLD


@pytest.mark.parametrize("email", ["a@shop.ca", "a@firma.de", "a@firma.at", "a@firma.ch", "a@firma.ae"])
def test_blocked_tlds_hold_even_when_country_says_us(email):
    assert cr.country_gate("US", email) == cr.HOLD


@pytest.mark.parametrize("phone", [
    "+1-416-555-0100", "+1 (647) 555 0100", "+1-604-555-0100", "416-555-0100", "4165550100",
    "+49 30 1234567", "0049 30 1234567", "+971 4 123 4567", "00971412345678"])
def test_blocked_phones_hold(phone):
    assert cr.country_gate("US", "a@corp.example", phone) == cr.HOLD


@pytest.mark.parametrize("phone", ["+1-212-555-0100", "+44 20 7946 0958", "+91 98765 43210", "", None])
def test_other_phones_pass(phone):
    assert cr.country_gate("US", "a@corp.example", phone) is None


def test_uk_pecr_blocks_free_mail_but_not_corporate():
    for email in ("a@gmail.com", "a@yahoo.com", "a@hotmail.com", "a@btinternet.com", "a@sky.com",
                  "a@virginmedia.com", "a@live.co.uk", "a@icloud.com", "a@proton.me"):
        assert cr.pecr_gate("UK", email) == cr.PECR_BLOCK, email
    assert cr.pecr_gate("UK", "jane@corp.co.uk") is None
    assert cr.pecr_gate("US", "a@gmail.com") is None       # PECR is UK only
    assert cr.pecr_gate("GB", "a@gmail.com") == cr.PECR_BLOCK


def test_freemail_list_is_loaded_from_shared_config():
    domains = load_freemail()
    assert len(domains) >= 40
    assert {"gmail.com", "yahoo.com", "hotmail.com", "btinternet.com", "sky.com", "virginmedia.com",
            "live.co.uk", "icloud.com", "proton.me"} <= domains
    assert is_free_mail("x@GMAIL.com") and is_free_mail("mail.gmail.com")
    assert not is_free_mail("x@corp.example") and not is_free_mail("")


def test_freemail_missing_file_raises_not_fails_open(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_freemail(str(tmp_path / "nope.txt"))


def test_dpdp_strict_mode_only_direct_or_role_emails_for_india():
    personal = "priya.sharma@corp.example"
    assert cr.dpdp_gate("IN", personal, "Pattern_Guess", strict=False) is None
    assert cr.dpdp_gate("IN", personal, "Pattern_Guess", strict=True) == cr.DPDP_BLOCK
    assert cr.dpdp_gate("IN", personal, "Scraped_Direct", strict=True) is None
    assert cr.dpdp_gate("IN", personal, " scraped_direct ", strict=True) is None
    assert cr.dpdp_gate("IN", "info@corp.example", None, strict=True) is None
    assert cr.dpdp_gate("India", "Sales@corp.example", "", strict=True) is None
    assert cr.dpdp_gate("US", personal, "Pattern_Guess", strict=True) is None


def test_check_country_policy_order_and_defaults():
    assert cr.check_country_policy("US", "a@corp.example") is None
    assert cr.check_country_policy("Canada", "a@gmail.com") == cr.HOLD
    assert cr.check_country_policy("UK", "a@gmail.com") == cr.PECR_BLOCK
    assert cr.check_country_policy("IN", "priya@corp.example", dpdp_strict=True) == cr.DPDP_BLOCK
