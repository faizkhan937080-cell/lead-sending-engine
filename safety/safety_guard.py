"""IMMUTABLE SAFETY GUARD (L2, IP1, MA8). PROTECTED FILE: owner approval required to change.

Hard-coded ceilings no config, env var, DB row or caller can raise. The module itself is
read-only at runtime, and verify_guard_integrity() lets CI/boot detect an edited file by
comparing its live SHA-256 with the EXPECTED_SAFETY_GUARD_SHA256 secret.
Print the current hash with:  python -m safety.safety_guard
"""
import hashlib
import hmac
import os
import re
import sys
import types
from pathlib import Path

FREE_GMAIL_MAX_COLD_PER_DAY = 15
FREE_GMAIL_MAX_TOTAL_PER_DAY = 30
CUSTOM_DOMAIN_MAX_COLD_PER_DAY = 50
MAX_BOUNCE_RATE = 0.02
MAX_SPAM_RATE = 0.001
MAX_SAME_COMPANY_DAYS = 10
MAX_CONCURRENT_SHARDS = 15

EXPECTED_ENV = "EXPECTED_SAFETY_GUARD_SHA256"
_FREE_PROVIDERS = frozenset({"gmail", "free_gmail", "gmail_free"})
_CUSTOM_PROVIDERS = frozenset(
    {"google_workspace", "custom_domain", "microsoft365", "zoho", "custom"})
_SHA_RE = re.compile(r"^[0-9a-f]{64}$")


class GuardIntegrityError(RuntimeError):
    """The safety guard file does not match the approved hash."""


def _count(value):
    """Requested limit as a non-negative int; garbage becomes 0 (fail closed)."""
    try:
        return max(int(value), 0)
    except (TypeError, ValueError, OverflowError):
        return 0


def _provider(provider):
    return str(provider or "").strip().lower()


def clamp_daily_limit(provider, requested_limit):
    """SD3: cold-send limit for one sender, never above its hard ceiling.

    Free Gmail 15, custom domain 50, unknown provider 15 (fail closed).
    """
    ceiling = (CUSTOM_DOMAIN_MAX_COLD_PER_DAY if _provider(provider) in _CUSTOM_PROVIDERS
               else FREE_GMAIL_MAX_COLD_PER_DAY)
    return min(_count(requested_limit), ceiling)


def clamp_total_limit(provider, requested_limit):
    """Cold + replies per day. Only free Gmail has a total ceiling (30); unknown = 30."""
    if _provider(provider) in _CUSTOM_PROVIDERS:
        return _count(requested_limit)
    return min(_count(requested_limit), FREE_GMAIL_MAX_TOTAL_PER_DAY)


def compute_guard_sha256():
    """Live SHA-256 (hex) of this very file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def verify_guard_integrity(expected_sha256):
    """MA8: True only if the live file hash equals the approved hash. Never raises."""
    expected = str(expected_sha256 or "").strip().lower()
    return bool(_SHA_RE.match(expected)) and hmac.compare_digest(compute_guard_sha256(), expected)


def require_guard_integrity(env=None):
    """Boot check: raise unless EXPECTED_SAFETY_GUARD_SHA256 is set and matches."""
    expected = (os.environ if env is None else env).get(EXPECTED_ENV)
    if not expected:
        raise GuardIntegrityError(f"{EXPECTED_ENV} is not set")
    if not verify_guard_integrity(expected):
        raise GuardIntegrityError("safety_guard.py does not match the approved hash")


class _ReadOnlyModule(types.ModuleType):
    def __setattr__(self, name, value):
        raise AttributeError(f"safety_guard is read-only (tried to set {name})")

    def __delattr__(self, name):
        raise AttributeError(f"safety_guard is read-only (tried to delete {name})")


sys.modules[__name__].__class__ = _ReadOnlyModule

if __name__ == "__main__":
    print(compute_guard_sha256())
