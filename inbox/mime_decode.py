"""Safe inbound MIME decoder (OS1, OS2, MA6). One job: raw IMAP bytes -> Inbound.

Uses email.policy.default (quoted-printable, base64, odd charsets decode without crashing). Gives
TWO different strings (MA6):
  visible_reply - only what the person typed; used ONLY for intent / opt-out / OOO (OS1)
  full_body     - everything incl. quoted and forwarded text; used ONLY for thread (X16) and
                  cross-domain referral (SD21) matching
"""
import re
from dataclasses import dataclass, field
from email import message_from_bytes, policy
from email.utils import getaddresses, parseaddr

from inbox import dsn_parser, reply_text

MAX_BODY_BYTES = 20 * 1024        # R4
_TAGS = re.compile(r"<[^>]+>")
_IDS = re.compile(r"<[^>\s]+>")


@dataclass
class Inbound:
    message_id: str = ""
    in_reply_to: str = ""
    references: tuple = ()
    from_addr: str = ""
    subject: str = ""
    headers: dict = field(default_factory=dict)       # lower-case name -> first value
    labels: tuple = ()
    visible_reply: str = ""
    full_body: str = ""
    dsn: object = None


def _text_of(part):
    try:
        return part.get_content()
    except Exception:                                   # unknown charset, broken encoding
        raw = part.get_payload(decode=True) or b""
        return raw.decode("utf-8", "replace")


def _body(msg):
    part = msg.get_body(preferencelist=("plain",))
    if part is not None:
        return _text_of(part)
    html = msg.get_body(preferencelist=("html",))
    return _TAGS.sub(" ", _text_of(html)) if html is not None else ""


def decode(raw, labels=()):
    msg = message_from_bytes(raw[:MAX_BODY_BYTES * 4] if isinstance(raw, bytes) else raw, policy=policy.default)
    headers = {}
    for name, value in msg.items():
        headers.setdefault(name.lower(), str(value))
    from_addr = parseaddr(headers.get("from", ""))[1].lower()
    refs = tuple(_IDS.findall(headers.get("references", "")))
    full = _body(msg)[:MAX_BODY_BYTES]
    out = Inbound(
        message_id=(_IDS.findall(headers.get("message-id", "")) or [""])[0],
        in_reply_to=(_IDS.findall(headers.get("in-reply-to", "")) or [""])[0], references=refs,
        from_addr=from_addr, subject=" ".join(headers.get("subject", "").split()), headers=headers,
        labels=tuple(labels), visible_reply=reply_text.parse_reply(full), full_body=full)
    if dsn_parser.looks_like_dsn(from_addr, headers.get("content-type", ""), out.subject):
        out.dsn = dsn_parser.parse_dsn(msg)
    return out


def all_addresses(inbound):
    """Every address in From/To/Cc/Reply-To (used by the referral matcher)."""
    values = [inbound.headers.get(h, "") for h in ("from", "to", "cc", "reply-to")]
    return {a.lower() for _, a in getaddresses(values) if a}
