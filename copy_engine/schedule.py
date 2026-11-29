"""CQ8: touch cadence. One job: how many touches a lead gets and when the next one is due.

Standard: Day 0, +3, +7 to +8. A 4th touch (+12 to +14) only for lead_score >= 85.
"""
from datetime import timedelta

PRIORITY_SCORE = 85
OFFSETS = {2: (3, 3), 3: (7, 8), 4: (12, 14)}


def max_touches(lead_score):
    return 4 if int(lead_score or 0) >= PRIORITY_SCORE else 3


def next_send_at(first_sent_at, next_touch, lead_score, rng):
    """UTC time the next touch is due, or None when the sequence is finished."""
    if next_touch not in OFFSETS or next_touch > max_touches(lead_score):
        return None
    low, high = OFFSETS[next_touch]
    return first_sent_at + timedelta(days=rng.randint(low, high))
