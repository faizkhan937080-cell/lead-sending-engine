"""Country gate, fail-closed (M1-M5, Z1, B1-B2, N1, MA4). One job: may we contact this country?

Returns a block code, or None when the lead may proceed. Time-of-day lives in send_window.py,
the free-mail list in freemail.py.
"""
import re

from safety.freemail import domain_of, is_free_mail

ALLOWED_COUNTRIES = frozenset({"US", "IN", "UK"})
HOLD = "COUNTRY_BLOCKED_HOLD"
PECR_BLOCK = "UK_PECR_FREEMAIL_BLOCK"
DPDP_BLOCK = "INDIA_DPDP_HOLD"
BLOCKED_TLDS = (".ca", ".de", ".at", ".ch", ".ae")
BLOCKED_PHONE_PREFIXES = ("+49", "+971")
BLOCKED_AREA_CODES = frozenset({"416", "647", "604"})  # Canadian +1 area codes
ROLE_LOCALS = frozenset({
    "info", "sales", "contact", "hello", "support", "admin", "office", "enquiries", "enquiry",
    "team", "hr", "careers", "marketing", "help", "mail", "press", "accounts", "billing"})

_ALIASES = {
    "IN": ("india", "ind", "in", "bharat"),
    "US": ("us", "usa", "united states", "united states of america", "america"),
    "UK": ("uk", "gb", "gbr", "united kingdom", "great britain", "britain", "england",
           "scotland", "wales", "northern ireland"),
    "CA": ("canada", "can", "ca"), "DE": ("germany", "deu", "ger", "de"),
    "AT": ("austria", "aut", "at"), "CH": ("switzerland", "che", "ch"),
    "AE": ("uae", "united arab emirates", "are", "ae"),
}
_LOOKUP = {name: code for code, names in _ALIASES.items() for name in names}


def normalize_country(value):
    """Z1: 'India'/'IND' -> 'IN', 'USA' -> 'US', 'GB' -> 'UK'. Unknown -> None."""
    key = re.sub(r"\s+", " ", str(value or "").replace(".", "").strip().lower())
    if key in _LOOKUP:
        return _LOOKUP[key]
    return key.upper() if re.fullmatch(r"[a-z]{2}", key) else None


def phone_blocked(phone):
    """True for +49, +971 and Canadian area codes 416/647/604 (with or without +1)."""
    raw = re.sub(r"[^\d+]", "", str(phone or ""))
    if raw.startswith("00"):
        raw = "+" + raw[2:]
    if not raw:
        return False
    if raw.startswith(BLOCKED_PHONE_PREFIXES):
        return True
    digits = raw.lstrip("+")
    if raw.startswith("+") and not digits.startswith("1"):
        return False
    national = digits[1:] if len(digits) == 11 and digits.startswith("1") else digits
    return len(national) == 10 and national[:3] in BLOCKED_AREA_CODES


def email_tld_blocked(email):
    return domain_of(email).endswith(BLOCKED_TLDS)


def is_role_email(email):
    local = str(email or "").strip().lower().split("@", 1)[0]
    return local in ROLE_LOCALS


def country_gate(country, email, phone=None):
    """M1/M2/Z1: only US, IN, UK pass; blocked TLDs and phone prefixes always hold."""
    if normalize_country(country) not in ALLOWED_COUNTRIES:
        return HOLD
    return HOLD if email_tld_blocked(email) or phone_blocked(phone) else None


def pecr_gate(country, email):
    """M4/MA4: UK outreach is corporate-only, so free-mail addresses are blocked."""
    if normalize_country(country) == "UK" and is_free_mail(email):
        return PECR_BLOCK
    return None


def dpdp_gate(country, email, source_type, strict):
    """N1: with INDIA_DPDP_STRICT_MODE on, India only for Scraped_Direct or role emails."""
    if not strict or normalize_country(country) != "IN":
        return None
    direct = str(source_type or "").strip().lower() == "scraped_direct"
    return None if direct or is_role_email(email) else DPDP_BLOCK


def check_country_policy(country, email, phone=None, source_type=None, dpdp_strict=False):
    """First failing rule wins; None means the country rules allow contact."""
    return (country_gate(country, email, phone) or pecr_gate(country, email)
            or dpdp_gate(country, email, source_type, dpdp_strict))
