"""Mailbox + reply + problem numbers (SD17, B6). One job: health of senders, replies and what needs a human.

Everything here is zero-PII: senders are shown as sender_<id>, never by address.
"""
from datetime import timedelta

from analytics import warmup_stats
from safety.safety_guard import MAX_BOUNCE_RATE, clamp_daily_limit


def mailboxes(conn, now):
    rows = conn.execute(
        "SELECT s.id, s.status, s.provider, s.geo_pool, s.daily_limit, s.daily_sent_utc, s.warmup_day, "
        "count(m.id) FILTER (WHERE m.status IN ('SENT', 'BOUNCED')), count(m.id) FILTER (WHERE m.status = 'BOUNCED') "
        "FROM sender_accounts s LEFT JOIN outreach_messages m ON m.sender_id = s.id AND m.sent_at_utc > %s "
        "GROUP BY s.id ORDER BY s.id", (now - timedelta(days=14),)).fetchall()
    warm = warmup_stats.today(conn, now.date())
    blank = {"warmup_sent": 0, "peer_replies": 0, "pending_queue": 0, "spam_rescues": 0}
    return [{"sender": f"sender_{i}", "status": st, "provider": prov, "pool": pool,
             "sent_today": sent_t, "daily_cap": clamp_daily_limit(prov, lim), "warmup_day": day,
             "sent_14d": sent, "bounce_rate_14d_pct": round(100.0 * b / sent, 2) if sent else 0.0,
             **warm.get(i, blank)}
            for i, st, prov, pool, lim, sent_t, day, sent, b in rows]


def replies(conn, now):
    today = now.date()
    intent = dict(conn.execute("SELECT intent_class, count(*) FROM approval_queue WHERE created_at::date = %s "
                               "GROUP BY 1", (today,)).fetchall())
    pending, overdue = conn.execute(
        "SELECT count(*) FILTER (WHERE status = 'PENDING'), count(*) FILTER (WHERE status = 'PENDING' "
        "AND sla_due_at_utc < %s) FROM approval_queue", (now,)).fetchone()
    optouts = conn.execute("SELECT count(*) FROM leads WHERE status = 'UNSUBSCRIBED' AND updated_at::date = %s",
                           (today,)).fetchone()[0]
    return {"by_intent_today": intent, "approvals_pending": pending, "approvals_overdue": overdue,
            "opt_outs_today": optouts}


def problems(conn, boxes, rep):
    """[(code, count, hint)] for the System_Problems_Log; empty list = all clear."""
    one = lambda sql: conn.execute(sql).fetchone()[0]
    found = [
        ("SENDER_AUTH_PAUSED", sum(b["status"] == "AUTH_PAUSED" for b in boxes), "check the app password"),
        ("SENDER_THROTTLED", sum(b["status"] == "THROTTLE_COOLDOWN" for b in boxes), "Google is rate limiting"),
        ("SENDER_HIGH_BOUNCE", sum(b["sent_14d"] >= 20 and b["bounce_rate_14d_pct"] >= MAX_BOUNCE_RATE * 100
                                   for b in boxes), "bounce rate too high"),
        ("APPROVALS_OVERDUE", rep["approvals_overdue"], "replies waiting more than 30 min"),
        ("COPY_ERRORS", one("SELECT count(*) FROM outreach_messages WHERE status = 'COPY_ERROR'"), "fix lead data"),
        ("LOCKED_SENDS", one("SELECT count(*) FROM outreach_messages WHERE status = 'SENDING_LOCKED' AND "
                             "locked_at_utc < now() - interval '45 minutes'"), "run recovery"),
        ("SOFT_BOUNCE_EXHAUSTED", one("SELECT count(*) FROM leads WHERE status = 'SOFT_BOUNCE_EXHAUSTED'"), "review"),
        ("SENDER_HOLD", one("SELECT count(*) FROM leads WHERE status = 'PAUSED_SENDER_HOLD'"), "sender is down"),
        ("INBOX_ERRORS", one("SELECT count(*) FROM inbox_seen WHERE outcome = 'ERROR'"), "inbound mail failed"),
        ("SYNC_DEAD_LETTER", one("SELECT count(*) FROM sync_dead_letter"), "rows the sync could not read"),
    ]
    return [(c, n, h) for c, n, h in found if n]
