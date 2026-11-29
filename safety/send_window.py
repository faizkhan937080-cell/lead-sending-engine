"""Send windows (M3, B2). One job: is now a valid local send time for this lead?

Rules: Mon-Fri 09:00-17:00 local, public holidays skipped, IANA zones handle DST.
US by state (CA/WA/OR Pacific, TX/IL Central, NY/FL Eastern); any other US state uses the
overlap window 11:30-13:30 America/New_York. IN = Asia/Kolkata, UK = Europe/London.
Unknown country -> never a send time.
"""
from datetime import time
from functools import lru_cache
from zoneinfo import ZoneInfo

import holidays

from safety.country_rules import normalize_country

US_STATE_TZ = {
    "CA": "America/Los_Angeles", "WA": "America/Los_Angeles", "OR": "America/Los_Angeles",
    "TX": "America/Chicago", "IL": "America/Chicago",
    "NY": "America/New_York", "FL": "America/New_York",
}
STATE_NAMES = {"california": "CA", "washington": "WA", "oregon": "OR", "texas": "TX",
               "illinois": "IL", "new york": "NY", "florida": "FL"}
COUNTRY_TZ = {"IN": "Asia/Kolkata", "UK": "Europe/London"}
BUSINESS_HOURS = (time(9, 0), time(17, 0))
OVERLAP_TZ = "America/New_York"
OVERLAP_HOURS = (time(11, 30), time(13, 30))
_HOLIDAY_CODE = {"US": "US", "IN": "IN", "UK": "GB"}


def _state_code(state):
    text = str(state or "").strip()
    return STATE_NAMES.get(text.lower(), text.upper())


def zone_and_hours(country, state=None):
    """M3: (IANA zone name, (start, end)) for a lead, or None for an unsupported country."""
    code = normalize_country(country)
    if code == "US":
        zone = US_STATE_TZ.get(_state_code(state))
        return (zone, BUSINESS_HOURS) if zone else (OVERLAP_TZ, OVERLAP_HOURS)
    return (COUNTRY_TZ[code], BUSINESS_HOURS) if code in COUNTRY_TZ else None


@lru_cache(maxsize=32)
def _calendar(code, subdiv):
    try:
        return holidays.country_holidays(_HOLIDAY_CODE[code], subdiv=subdiv or None)
    except (NotImplementedError, KeyError):
        return holidays.country_holidays(_HOLIDAY_CODE[code])


def is_holiday(local_date, country, state=None):
    """B2: public holiday in the lead's country (US state holidays when the state is known)."""
    code = normalize_country(country)
    if code not in _HOLIDAY_CODE:
        return True  # unknown -> treat as blocked
    subdiv = _state_code(state) if code == "US" and _state_code(state) in US_STATE_TZ else None
    return local_date in _calendar(code, subdiv)


def is_send_time(now_utc, country, state=None):
    """True only inside the lead's local window on a working, non-holiday weekday."""
    if now_utc.tzinfo is None:
        raise ValueError("now_utc must be timezone-aware")
    plan = zone_and_hours(country, state)
    if plan is None:
        return False
    zone, (start, end) = plan
    local = now_utc.astimezone(ZoneInfo(zone))
    if local.weekday() >= 5 or is_holiday(local.date(), country, state):
        return False
    return start <= local.time() < end
