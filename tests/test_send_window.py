from datetime import datetime, timezone

import pytest

from safety.send_window import is_send_time, zone_and_hours


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


@pytest.mark.parametrize("state,zone", [
    ("CA", "America/Los_Angeles"), ("WA", "America/Los_Angeles"), ("OR", "America/Los_Angeles"),
    ("TX", "America/Chicago"), ("IL", "America/Chicago"),
    ("NY", "America/New_York"), ("FL", "America/New_York"),
    ("California", "America/Los_Angeles"), ("new york", "America/New_York"), (" tx ", "America/Chicago")])
def test_us_state_to_zone(state, zone):
    assert zone_and_hours("US", state)[0] == zone


@pytest.mark.parametrize("state", [None, "", "CO", "Austin", "ZZ"])
def test_unknown_us_state_uses_overlap_window(state):
    zone, (start, end) = zone_and_hours("USA", state)
    assert zone == "America/New_York" and (start.hour, start.minute) == (11, 30)
    assert (end.hour, end.minute) == (13, 30)


def test_other_countries_and_unknown():
    assert zone_and_hours("India")[0] == "Asia/Kolkata"
    assert zone_and_hours("GB")[0] == "Europe/London"
    assert zone_and_hours("Canada") is None and zone_and_hours(None) is None


def test_est_vs_pst_same_instant_different_answers():
    instant = utc(2026, 3, 10, 14, 30)   # Tue: 10:30 New York (EDT), 07:30 Los Angeles (PDT)
    assert is_send_time(instant, "US", "NY") is True
    assert is_send_time(instant, "US", "CA") is False
    assert is_send_time(utc(2026, 3, 10, 16, 0), "US", "CA") is True    # 09:00 PDT
    assert is_send_time(utc(2026, 3, 10, 15, 59), "US", "CA") is False


def test_dst_shift_moves_the_utc_window():
    before = utc(2026, 3, 3, 13, 30)    # EST (UTC-5): 08:30, too early
    after = utc(2026, 3, 10, 13, 30)    # EDT (UTC-4): 09:30, inside
    assert is_send_time(before, "US", "NY") is False
    assert is_send_time(after, "US", "NY") is True


def test_overlap_window_edges():
    assert is_send_time(utc(2026, 3, 10, 15, 29), "US", None) is False   # 11:29 EDT
    assert is_send_time(utc(2026, 3, 10, 15, 30), "US", None) is True    # 11:30
    assert is_send_time(utc(2026, 3, 10, 17, 29), "US", None) is True    # 13:29
    assert is_send_time(utc(2026, 3, 10, 17, 30), "US", None) is False   # 13:30


def test_weekends_are_skipped():
    assert is_send_time(utc(2026, 3, 14, 15, 0), "US", "NY") is False    # Saturday
    assert is_send_time(utc(2026, 3, 15, 15, 0), "US", "NY") is False    # Sunday


def test_public_holidays_are_skipped():
    assert is_send_time(utc(2026, 12, 25, 15, 0), "US", "NY") is False   # Christmas Day (Fri)
    assert is_send_time(utc(2026, 12, 24, 15, 0), "US", "NY") is True    # normal Thursday
    assert is_send_time(utc(2026, 12, 25, 11, 0), "UK") is False
    assert is_send_time(utc(2026, 1, 26, 5, 0), "IN") is False           # Republic Day, 10:30 IST
    assert is_send_time(utc(2026, 1, 27, 5, 0), "IN") is True


def test_india_and_uk_hours():
    assert is_send_time(utc(2026, 3, 10, 3, 30), "IN") is True           # 09:00 IST
    assert is_send_time(utc(2026, 3, 10, 3, 29), "IN") is False
    assert is_send_time(utc(2026, 7, 14, 8, 0), "UK") is True            # 09:00 BST (UTC+1)
    assert is_send_time(utc(2026, 1, 13, 8, 59), "UK") is False          # 08:59 GMT
    assert is_send_time(utc(2026, 1, 13, 9, 0), "UK") is True            # 09:00 GMT


def test_unknown_country_never_sends_and_naive_time_rejected():
    assert is_send_time(utc(2026, 3, 10, 15, 0), "Canada") is False
    with pytest.raises(ValueError):
        is_send_time(datetime(2026, 3, 10, 15, 0), "US", "NY")
