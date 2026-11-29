"""Reply drafts (B2). One job: draft text with two meeting slots, and the Gmail Draft (IMAP APPEND).

Slots: the next two business days, 11:00 and 15:00 in the lead's zone - EST/EDT for US and UK
leads (spec), IST for India. The draft is plain text and always complete: no placeholders.
"""
import re
from datetime import datetime
from email.message import EmailMessage
from zoneinfo import ZoneInfo

from inbox.ooo import next_business_day

ZONES = {"US": "America/New_York", "UK": "America/New_York", "IN": "Asia/Kolkata"}
OPENERS = {
    "POSITIVE": "Thanks for getting back to me. I would be glad to walk you through it.",
    "QUESTION": "Thanks for the question. The quickest way to answer it properly is a short call.",
    "REFERRAL_HOT": "Thank you for passing this along. I would be glad to introduce myself properly.",
    "UNCERTAIN": "Thanks for your reply. A short call would make this much easier to sort out.",
}
_APPENDUID = re.compile(rb"APPENDUID\s+\d+\s+(\d+)")


def slots(now, zone_name):
    """Two options: next business day 11:00 and the business day after at 15:00 (lead's zone)."""
    zone = ZoneInfo(zone_name)
    first = next_business_day(now.astimezone(zone).date())
    second = next_business_day(first)
    return [datetime(first.year, first.month, first.day, 11, 0, tzinfo=zone),
            datetime(second.year, second.month, second.day, 15, 0, tzinfo=zone)]


def build_body(intent, first_name, sender_name, zone_name, now):
    first, second = slots(now, zone_name or ZONES["US"])
    fmt = lambda d: d.strftime("%A %d %B, %I:%M %p ") + d.tzname()
    who = (sender_name or "Faiz").split(" ")[0]
    name = (first_name or "").strip().split(" ")[0]
    return (f"{'Hi ' + name + ',' if name else 'Hi,'}\n\n{OPENERS.get(intent, OPENERS['UNCERTAIN'])} "
            f"Would one of these work for a 15 minute call?\n\n- {fmt(first)}\n- {fmt(second)}\n\n"
            f"If neither suits, tell me what does and I will adapt.\n\nBest,\n{who}")


def append_draft(box, to_addr, from_addr, subject, body, in_reply_to, now):
    """IMAP APPEND to the Drafts folder. Returns the draft UID (str) or None. Never raises."""
    msg = EmailMessage()
    msg["From"], msg["To"] = from_addr, to_addr
    msg["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject}"
    if in_reply_to:
        msg["In-Reply-To"] = msg["References"] = in_reply_to
    msg.set_content(body)
    try:
        status, data = box.append_draft(msg.as_bytes(), now)
    except Exception:
        return None
    found = _APPENDUID.search(b" ".join(x for x in (data or []) if isinstance(x, bytes)))
    return found.group(1).decode() if status == "OK" and found else None
