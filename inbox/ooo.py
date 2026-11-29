"""Out-of-office dates (C6). One job: when to resume a follow-up after an auto-reply.

Reads a return date like "back on 12 December", "returning Dec 12, 2026" or "until 2026-12-12".
Resume = return date + 1 business day at 14:00 UTC. No date found: +7 days.
"""
import re
from datetime import datetime, timedelta, timezone

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_ISO = re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b")
_DAY_FIRST = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MON}(?:,?\s+(20\d\d))?", re.I)
_MON_FIRST = re.compile(rf"\b{_MON}\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(20\d\d))?", re.I)
FALLBACK_DAYS = 7


def return_date(text, today):
    """First plausible future date (a datetime.date) in the text, else None."""
    t = str(text or "")
    cands = []
    for m in _ISO.finditer(t):
        cands.append((int(m[1]), int(m[2]), int(m[3])))
    for m in _DAY_FIRST.finditer(t):
        cands.append((int(m[3]) if m[3] else None, MONTHS[m[2][:3].lower()], int(m[1])))
    for m in _MON_FIRST.finditer(t):
        cands.append((int(m[3]) if m[3] else None, MONTHS[m[1][:3].lower()], int(m[2])))
    for year, month, day in cands:
        for y in ([year] if year else [today.year, today.year + 1]):
            try:
                d = datetime(y, month, day).date()
            except ValueError:
                continue
            if today <= d <= today + timedelta(days=180):
                return d
    return None


def next_business_day(day):
    day += timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def resume_at(text, now):
    """UTC datetime when follow-ups may continue."""
    found = return_date(text, now.date())
    if found is None:
        return now + timedelta(days=FALLBACK_DAYS)
    d = next_business_day(found)
    return datetime(d.year, d.month, d.day, 14, 0, tzinfo=timezone.utc)
