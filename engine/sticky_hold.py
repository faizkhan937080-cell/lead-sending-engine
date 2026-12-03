"""Sticky-sender deadlock handler (X11). One job: follow-ups whose own mailbox is down.

Follow-ups must leave from the mailbox that sent Email 1. If that mailbox stays down:
due follow-up -> PAUSED_SENDER_HOLD (up to 5 days; resumes if the sender comes back)
 -> SENDER_ABORTED_COOLDOWN for 30 days -> then a FRESH Email 1 from a healthy sender (old rows archived).
"""
from datetime import timedelta

from sync import statuses

HOLD_DAYS, COOLDOWN_DAYS, ARCHIVE_OFFSET = 5, 30, 100
DOWN = ("AUTH_PAUSED", "INCUBATION", "STANDBY", "PAUSED", "REMOVED")



def hold_due(conn, now):
    return conn.execute(
        "UPDATE leads l SET status = %s, hold_started_utc = %s, updated_at = now() WHERE l.status = %s "
        "AND l.sequence_step BETWEEN 1 AND 3 AND l.next_send_at_utc <= %s AND NOT EXISTS ("
        "SELECT 1 FROM sender_accounts s WHERE s.id = l.sticky_sender_id AND NOT s.status = ANY(%s)) "
        "RETURNING 1", (statuses.SENDER_HOLD, now, statuses.CONTACTED, now, list(DOWN))).rowcount


def resume_healthy(conn):
    return conn.execute(
        "UPDATE leads l SET status = %s, hold_started_utc = NULL, updated_at = now() WHERE l.status = %s "
        "AND EXISTS (SELECT 1 FROM sender_accounts s WHERE s.id = l.sticky_sender_id AND s.status = 'ACTIVE') "
        "RETURNING 1", (statuses.CONTACTED, statuses.SENDER_HOLD)).rowcount


def abort_stale(conn, now):
    return conn.execute(
        "UPDATE leads SET status = %s, sticky_sender_id = NULL, hold_started_utc = NULL, next_send_at_utc = %s, "
        "updated_at = now() WHERE status = %s AND hold_started_utc <= %s RETURNING 1",
        (statuses.SENDER_ABORTED, now + timedelta(days=COOLDOWN_DAYS), statuses.SENDER_HOLD,
         now - timedelta(days=HOLD_DAYS))).rowcount


def restart_fresh(conn, now):
    """Cooldown over: archive the old thread (touch + 100) and make the lead eligible for a new Email 1."""
    ids = [r[0] for r in conn.execute("SELECT id FROM leads WHERE status = %s AND next_send_at_utc <= %s",
                                      (statuses.SENDER_ABORTED, now)).fetchall()]
    if ids:
        conn.execute("UPDATE outreach_messages SET touch_number = touch_number + %s WHERE lead_id = ANY(%s) "
                     "AND touch_number < %s", (ARCHIVE_OFFSET, ids, ARCHIVE_OFFSET))
        conn.execute("UPDATE leads SET status = %s, sequence_step = 0, next_send_at_utc = NULL, "
                     "updated_at = now() WHERE id = ANY(%s)", (statuses.APPROVED, ids))
    return len(ids)


def run(conn, now):
    return {"held": hold_due(conn, now), "resumed": resume_healthy(conn),
            "aborted": abort_stale(conn, now), "restarted": restart_fresh(conn, now)}
