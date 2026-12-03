"""Lead-only gate (PR #29). One job: decide that a message can NEVER reach /inbox because it is automated or promotional.

The gate runs before any matching, so a newsletter that mentions a lead's company, or one that came from a lead's own
address with bulk headers, is dropped. Bounces are handled earlier, by the bounce pipeline only.
"""
import re

BLOCKED_PREFIXES = ("noreply@", "no-reply@", "no_reply@", "donotreply@", "do-not-reply@", "newsletter@", "marketing@",
                    "promo@", "promotions@", "notifications@", "notification@", "updates@", "mailer-daemon@",
                    "postmaster@", "billing@", "alerts@", "news@")
BLOCKED_DOMAINS = ("accounts.google.com", "google.com", "googlemail.com", "mail.google.com")
_BULK = re.compile(r"\b(bulk|list|junk)\b", re.I)
_REPLY_SUBJECT = re.compile(r"^\s*(re|fwd?|aw|sv)\s*:", re.I)


def is_blocked(inbound):
    """True for any automated, bulk or system mail (headers or sender address)."""
    h, addr = inbound.headers, inbound.from_addr.lower()
    if "list-unsubscribe" in h or "x-auto-response-suppress" in h:
        return True
    if _BULK.search(h.get("precedence", "")) or h.get("auto-submitted", "no").strip().lower() not in ("", "no"):
        return True
    return addr.startswith(BLOCKED_PREFIXES) or addr.rsplit("@", 1)[-1] in BLOCKED_DOMAINS


def looks_like_reply(inbound):
    """A human answer carries threading headers or a Re:/Fwd: subject (needed before a referral guess)."""
    return bool(inbound.in_reply_to or inbound.references or _REPLY_SUBJECT.match(inbound.subject or ""))
