"""Warm-up plan (PR #38, WU2). One job: how many warm-up mails one mailbox may send today, and to whom.

Free-Gmail-safe progressive ramp per mailbox (day 1 = first day): days 1-3 4-6/day, 4-7 8-12, 8-11 14-18,
12+ 20-25. The exact number inside each band is a stable hash of mailbox + date. One (sender -> receiver)
pair gets at most 2-3 fresh threads a day, so a small pool stays natural; a bigger pool scales with no code change.
Sends are spread over a UTC window, 1-2 per mailbox per 30-minute tick.
"""
import hashlib
import math
from datetime import timedelta, timezone

from engine import ops_events

RAMP = ((3, (4, 6)), (7, (8, 12)), (11, (14, 18)), (10**6, (20, 25)))
WINDOW_UTC = (4, 22)             # fresh warm-up mail only between 04:00 and 22:00 UTC
PER_TICK = (1, 2)
RECOVERY_PER_DAY = (2, 4)         # PR #40: a WARMUP mailbox with recent spam stays in WARMUP at a recovery pace and does not climb


def _h(*parts):
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:12], 16)


def band(day):
    return next(b for top, b in RAMP if max(int(day), 1) <= top)


def daily_target(day, sender_id, utc_date):
    lo, hi = band(day)
    return lo + _h("t", sender_id, utc_date) % (hi - lo + 1)


def recovery_target(sender_id, utc_date):
    lo, hi = RECOVERY_PER_DAY
    return lo + _h("r", sender_id, utc_date) % (hi - lo + 1)


def note_throttle(conn, tenant_id, sender_id, now):
    """One WARMUP_RECOVERY_THROTTLE ops_events row per mailbox per UTC day."""
    seen = conn.execute("SELECT 1 FROM ops_events WHERE sender_id = %s AND kind = 'WARMUP_RECOVERY_THROTTLE' "
                        "AND created_at_utc >= date_trunc('day', %s::timestamptz)", (sender_id, now)).fetchone()
    if not seen:
        ops_events.emit(conn, "recovery_warmup", "WARMUP_RECOVERY_THROTTLE", 1, sender_id, tenant_id)


def pair_cap(sender_id, peer_id, utc_date):
    return 2 + _h("p", sender_id, peer_id, utc_date) % 2


def in_window(now):
    return WINDOW_UTC[0] <= now.astimezone(timezone.utc).hour < WINDOW_UTC[1]


def allowance(target, now):
    """How many of today's sends may already be out at this moment (spread over the window)."""
    n = now.astimezone(timezone.utc)
    done = (n.hour + n.minute / 60 - WINDOW_UTC[0]) / (WINDOW_UTC[1] - WINDOW_UTC[0])
    return min(target, max(1, math.ceil(target * min(max(done, 0), 1) + 0.0001)))


def tick_quota(rng, target, sent_today, now):
    """Sends for this tick: 0 when ahead of the pace or done, else 1-2."""
    room = allowance(target, now) - sent_today
    return 0 if room <= 0 else min(room, rng.choice(PER_TICK))


def recent_spam(conn, sender_id, now, days=3):
    return conn.execute("SELECT count(*) FROM seed_placement_logs WHERE sender_id = %s AND placement = 'SPAM' "
                        "AND tested_at_utc > %s", (sender_id, now - timedelta(days=days))).fetchone()[0] > 0


def todays_counts(conn, sender_id, today, tenant_id):
    """({peer id: fresh sent to it today}, total fresh today)."""
    rows = conn.execute("SELECT peer_sender_id, count(*) FROM warmup_sends WHERE tenant_id = %s AND sender_id = %s "
                        "AND utc_date = %s AND kind = 'FRESH' GROUP BY 1", (tenant_id, sender_id, today)).fetchall()
    per = {p: n for p, n in rows}
    return per, sum(per.values())


def record(conn, tenant_id, sender_id, peer_id, kind, today):
    conn.execute("INSERT INTO warmup_sends (tenant_id, sender_id, peer_sender_id, kind, utc_date) "
                 "VALUES (%s, %s, %s, %s, %s)", (tenant_id, sender_id, peer_id, kind, today))
