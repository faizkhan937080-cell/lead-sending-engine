"""Bounce / DSN parser (X17, OS2). One job: read a delivery-status notice.

Detects mailer-daemon / postmaster / multipart/report. 5.x.x = permanent (hard), 4.x.x = temporary
(soft). An "Action: delayed" notice is only a warning and counts as nothing.
"""
import re
from dataclasses import dataclass

_STATUS = re.compile(r"\b([45])\.(\d{1,3})\.(\d{1,3})\b")
_SMTP = re.compile(r"\b([45]\d\d)[ -]")
_MID = re.compile(r"^message-id:\s*(<[^>\s]+>)", re.I | re.M)
_RECIPIENT = re.compile(r"(?:final|original)-recipient:\s*(?:rfc822;)?\s*<?([^\s<>;]+@[^\s<>;]+)>?", re.I)
_SOFT_SMTP = {"450", "451", "452", "421", "422"}


@dataclass(frozen=True)
class Dsn:
    kind: str                 # HARD | SOFT | DELAYED | UNKNOWN
    status: str = ""
    original_message_id: str = ""
    recipient: str = ""


def looks_like_dsn(from_addr, content_type, subject=""):
    local = str(from_addr).split("@")[0].lower()
    return (local in ("mailer-daemon", "postmaster", "mail-daemon") or "multipart/report" in content_type.lower()
            or bool(re.match(r"\s*(undeliverable|delivery status notification|mail delivery failed)", subject, re.I)))


def _flat(item):
    """Header lines (and any nested text) of a report sub-part, without re-serialising the message."""
    if isinstance(item, list):
        return "\n".join(_flat(x) for x in item)
    if not hasattr(item, "items"):
        return str(item)
    lines = [f"{k}: {v}" for k, v in item.items()]
    payload = item.get_payload() if hasattr(item, "get_payload") else ""
    return "\n".join(lines + [_flat(payload) if payload and not isinstance(payload, str) else str(payload or "")])


def _texts(msg):
    out = []
    for part in msg.walk():
        try:
            if part.get_content_type() in ("message/delivery-status", "message/rfc822", "text/rfc822-headers"):
                out.append(_flat(part.get_payload()))
            elif part.get_content_type() == "text/plain":
                out.append(part.get_content())
        except Exception:
            continue
    return "\n".join(out)


def _status_code(text):
    m = re.search(r"^status:\s*([45]\.\d{1,3}\.\d{1,3})", text, re.I | re.M) or _STATUS.search(text)
    if m:
        return m.group(1) if m.lastindex == 1 else f"{m.group(1)}.{m.group(2)}.{m.group(3)}"
    code = _SMTP.search(text)
    return code.group(1) if code else ""


def parse_dsn(msg):
    text = _texts(msg)
    status = _status_code(text)
    action = re.search(r"^action:\s*(\w+)", text, re.I | re.M)
    if action and action.group(1).lower() == "delayed":
        kind = "DELAYED"
    elif status.startswith("5") or status in ("550", "551", "552", "553", "554"):
        kind = "HARD"
    elif status.startswith("4") or status in _SOFT_SMTP:
        kind = "SOFT"
    else:
        kind = "UNKNOWN"
    original = _MID.search(text)
    rcpt = _RECIPIENT.search(text)
    return Dsn(kind, status, original.group(1) if original else "", rcpt.group(1).lower() if rcpt else "")
