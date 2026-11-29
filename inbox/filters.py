"""Header filters for the watcher (X13, X14, SD21, C6). One job: yes/no questions about one email.

is_self        Step 2: our own warm-up mail or one of our mailboxes (never a lead reply)
is_auto        Step 3: auto-responders, out-of-office, ticket bots (not a human reply)
is_promo       Step 3.5: newsletters / promotions / system mail (dropped silently)
"""
import re

SYSTEM_PREFIXES = ("noreply@", "no-reply@", "donotreply@", "do-not-reply@", "newsletter@",
                   "notifications@", "notification@", "updates@", "marketing@", "billing@")
BULK_HEADERS = ("list-unsubscribe", "list-id", "feedback-id", "x-campaign-id", "x-sg-eid", "x-mc-user")
BULK_PHRASES = ("view in browser", "view this email in your browser", "manage preferences",
                "manage your preferences", "you are receiving this email because")
NON_PRIMARY = ("promotions", "social", "updates", "forums")
TICKET_BOTS = ("zendesk", "freshdesk", "helpscout", "servicedesk", "kayako")
_OOO = re.compile(r"out of (the )?office|automatic reply|auto[- ]?reply|on (annual )?leave|on vacation|"
                  r"away from (my )?(desk|email)|will (be )?return|currently away", re.I)


def is_self(inbound, own_emails, warmup_check):
    """warmup_check(message_id, token) -> bool is engine.warmup.is_warmup_message."""
    token = inbound.headers.get("x-warmup-token")
    if token and warmup_check(inbound.message_id, token):
        return True
    return inbound.from_addr in own_emails


def is_ticket_bot(inbound):
    blob = (inbound.from_addr + " " + inbound.headers.get("x-mailer", "") + " "
            + inbound.headers.get("message-id", "")).lower()
    return any(bot in blob for bot in TICKET_BOTS)


def is_auto(inbound):
    h = inbound.headers
    if h.get("auto-submitted", "no").strip().lower() not in ("", "no"):
        return True
    if "x-auto-response-suppress" in h or h.get("return-path", "").strip() == "<>":
        return True
    if re.search(r"\b(bulk|auto_reply|list)\b", h.get("precedence", ""), re.I):
        return True
    return is_ticket_bot(inbound)


def is_ooo(inbound):
    return bool(_OOO.search(inbound.subject) or (is_auto(inbound) and _OOO.search(inbound.visible_reply)))


def _labels(inbound):
    return " ".join(inbound.labels).lower().replace("_", "")


def is_promo(inbound):
    h = inbound.headers
    if any(name in h for name in BULK_HEADERS) or inbound.from_addr.startswith(SYSTEM_PREFIXES):
        return True
    if any(tag in _labels(inbound) for tag in NON_PRIMARY):
        return True
    low = inbound.full_body.lower()
    return any(phrase in low for phrase in BULK_PHRASES)


def cheap_skip(headers, from_addr, own_emails, warmup_check, message_id=""):
    """Header-only pre-check (R4): True = do not even download the body."""
    token = headers.get("x-warmup-token")
    if from_addr in own_emails or (token and warmup_check(message_id, token)):
        return True
    threaded = headers.get("in-reply-to") or headers.get("references")
    return any(n in headers for n in BULK_HEADERS) and not threaded
