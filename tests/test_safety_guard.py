import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

from safety import safety_guard as guard

GUARD_FILE = Path(guard.__file__)


def test_ceilings_are_the_approved_numbers():
    assert guard.FREE_GMAIL_MAX_COLD_PER_DAY == 15
    assert guard.FREE_GMAIL_MAX_TOTAL_PER_DAY == 30
    assert guard.CUSTOM_DOMAIN_MAX_COLD_PER_DAY == 50
    assert guard.MAX_BOUNCE_RATE == 0.02 and guard.MAX_SPAM_RATE == 0.001
    assert guard.MAX_SAME_COMPANY_DAYS == 10 and guard.MAX_CONCURRENT_SHARDS == 15


@pytest.mark.parametrize("provider,asked,expected", [
    ("gmail", 100, 15), ("gmail", 15, 15), ("gmail", 10, 10), ("Gmail ", 99, 15),
    ("google_workspace", 500, 50), ("custom_domain", 50, 50), ("custom_domain", 20, 20),
    ("some_new_provider", 100, 15), (None, 100, 15), ("", 100, 15),   # unknown: fail closed
    ("gmail", -5, 0), ("gmail", None, 0), ("gmail", "abc", 0), ("gmail", float("nan"), 0),
    ("gmail", float("inf"), 0), ("custom_domain", "40", 40), ("gmail", 14.9, 14),
])
def test_clamp_daily_limit_never_exceeds_ceiling(provider, asked, expected):
    assert guard.clamp_daily_limit(provider, asked) == expected


def test_clamp_total_limit():
    assert guard.clamp_total_limit("gmail", 500) == 30
    assert guard.clamp_total_limit("unknown", 500) == 30
    assert guard.clamp_total_limit("gmail", 12) == 12
    assert guard.clamp_total_limit("custom_domain", 120) == 120


def test_module_is_read_only_at_runtime(monkeypatch):
    with pytest.raises(AttributeError, match="read-only"):
        guard.FREE_GMAIL_MAX_COLD_PER_DAY = 9999
    with pytest.raises(AttributeError, match="read-only"):
        monkeypatch.setattr(guard, "MAX_BOUNCE_RATE", 0.5)
    with pytest.raises(AttributeError, match="read-only"):
        del guard.MAX_SPAM_RATE
    assert guard.FREE_GMAIL_MAX_COLD_PER_DAY == 15


def test_live_hash_matches_file_bytes():
    assert guard.compute_guard_sha256() == hashlib.sha256(GUARD_FILE.read_bytes()).hexdigest()


def test_verify_guard_integrity():
    live = guard.compute_guard_sha256()
    assert guard.verify_guard_integrity(live)
    assert guard.verify_guard_integrity(live.upper() + "  ")
    for bad in ("0" * 64, live[:-1], "", None, "not-a-hash", 123):
        assert guard.verify_guard_integrity(bad) is False


def test_edited_guard_file_fails_the_check(tmp_path):
    approved = guard.compute_guard_sha256()
    evil = tmp_path / "safety_guard.py"
    evil.write_text(GUARD_FILE.read_text().replace("= 15\n", "= 150\n", 1))
    spec = importlib.util.spec_from_file_location("evil_guard", evil)
    module = importlib.util.module_from_spec(spec)
    sys.modules["evil_guard"] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop("evil_guard", None)
    assert module.FREE_GMAIL_MAX_COLD_PER_DAY == 150
    assert module.verify_guard_integrity(approved) is False
    assert module.compute_guard_sha256() != approved


def test_require_guard_integrity():
    live = guard.compute_guard_sha256()
    guard.require_guard_integrity({guard.EXPECTED_ENV: live})
    with pytest.raises(guard.GuardIntegrityError, match="not set"):
        guard.require_guard_integrity({})
    with pytest.raises(guard.GuardIntegrityError, match="approved hash"):
        guard.require_guard_integrity({guard.EXPECTED_ENV: "1" * 64})
