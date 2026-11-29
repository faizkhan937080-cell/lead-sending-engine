"""Re-verification HTTP client (X19, R2). One job: the `verifier(email, api_key)` for reverify.py.

Needs REVERIFY_API_KEY (sent as a Bearer header, never in the URL) and REVERIFY_API_URL
(https only). The reply JSON must have "status" or "result". If the service is down, slow or
unclear, we fall back to a local DNS MX check: no MX = 'invalid', otherwise 'unknown', which
leaves the lead STALE (we never call an address valid without the API saying so).
"""
import json
import urllib.error
import urllib.request

from sync import mx_lookup
from safety.freemail import domain_of

TIMEOUT_S = 15
VALID = {"valid", "deliverable", "ok", "safe"}
INVALID = {"invalid", "undeliverable", "bad", "reject"}


class VerifierAuthError(RuntimeError):
    """The API refused our key (401/403)."""


def _verdict(payload):
    word = str(payload.get("status") or payload.get("result") or "").strip().lower()
    return "valid" if word in VALID else "invalid" if word in INVALID else "unknown"


class HttpVerifier:
    def __init__(self, url, timeout=TIMEOUT_S, opener=None, resolver=None):
        if not str(url or "").startswith("https://"):
            raise ValueError("REVERIFY_API_URL must start with https://")
        self.url, self.timeout, self.resolver = url, timeout, resolver
        self.opener = opener or urllib.request.urlopen

    def _call(self, email, api_key):
        request = urllib.request.Request(
            self.url, data=json.dumps({"email": email}).encode(), method="POST",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})
        with self.opener(request, timeout=self.timeout) as reply:
            return _verdict(json.loads(reply.read().decode("utf-8")))

    def __call__(self, email, api_key):
        try:
            return self._call(email, api_key)
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise VerifierAuthError("verifier rejected the API key") from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            pass
        return local_fallback(email, self.resolver)


def local_fallback(email, resolver=None):
    found = mx_lookup.lookup(domain_of(email), resolver)
    return "invalid" if found and found[0] == "NO_MX" else "unknown"


def make_verifier(env, resolver=None):
    """HttpVerifier when REVERIFY_API_URL is set, else a local-MX-only verifier."""
    url = env.get("REVERIFY_API_URL")
    if url:
        return HttpVerifier(url, resolver=resolver)
    return lambda email, api_key: local_fallback(email, resolver)
