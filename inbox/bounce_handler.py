"""Step 1: bounce handling (X17, OS2). One job: apply a parsed DSN to the database.

HARD (5.x.x): outreach BOUNCED, lead BOUNCED, GLOBAL EMAIL suppression. SOFT (4.x.x): three strikes of
backoff, 4 h -> 24 h -> 72 h; the touch is re-queued each time; a failure after the 72 h try = SOFT_BOUNCE_EXHAUSTED.
"""
from datetime import timedelta

from engine import outbox
from safety.suppression import add_suppression
from sync import statuses

BACKOFF_HOURS = (4, 24, 72)


def find_target(conn, tenant_id, sender_id, dsn):
    """(outreach_id, lead_id, lead_email, touch, status) of the message that bounced, or None."""
    sql = ("SELECT m.id, m.lead_id, l.email_lower, m.touch_number, m.status FROM outreach_messages m "
           "JOIN leads l ON l.id = m.lead_id WHERE m.tenant_id = %s AND ")
    if dsn.original_message_id:
        row = conn.execute(sql + "m.message_id_header = %s LIMIT 1", (tenant_id, dsn.original_message_id)).fetchone()
        if row:
            return row
    if dsn.recipient:
        return conn.execute(sql + "l.email_lower = %s AND m.sender_id = %s AND m.status IN ('SENT', "
                            "'SOFT_BOUNCE_RETRY') ORDER BY m.touch_number DESC LIMIT 1",
                            (tenant_id, dsn.recipient, sender_id)).fetchone()
    return None


def hard_bounce(conn, tenant_id, target):
    outreach_id, lead_id, email, _, _ = target
    outbox.mark_bounced(conn, outreach_id, lead_id)
    add_suppression(conn, tenant_id, "EMAIL", "HARD_BOUNCE", email=email)
    return "BOUNCE_HARD"


def soft_bounce(conn, target, now):
    outreach_id, lead_id, _, touch, status = target
    if status == "SOFT_BOUNCE_EXHAUSTED":
        return "BOUNCE_SOFT_EXHAUSTED"
    strikes = conn.execute("UPDATE outreach_messages SET soft_bounce_count = soft_bounce_count + 1 "
                           "WHERE id = %s RETURNING soft_bounce_count", (outreach_id,)).fetchone()[0]
    if strikes > len(BACKOFF_HOURS):
        conn.execute("UPDATE outreach_messages SET status = 'SOFT_BOUNCE_EXHAUSTED', next_retry_at_utc = NULL "
                     "WHERE id = %s", (outreach_id,))
        conn.execute("UPDATE leads SET status = %s, next_send_at_utc = NULL, updated_at = now() WHERE id = %s",
                     (statuses.SOFT_EXHAUSTED, lead_id))
        return "BOUNCE_SOFT_EXHAUSTED"
    retry_at = now + timedelta(hours=BACKOFF_HOURS[strikes - 1])
    conn.execute("UPDATE outreach_messages SET status = 'SOFT_BOUNCE_RETRY', next_retry_at_utc = %s WHERE id = %s",
                 (retry_at, outreach_id))
    # Rewind the lead one step so the sender picks the SAME touch again at retry time.
    state = statuses.CONTACTED if touch > 1 else statuses.APPROVED
    conn.execute("UPDATE leads SET status = %s, sequence_step = %s, next_send_at_utc = %s, updated_at = now() "
                 "WHERE id = %s AND sequence_step = %s AND status IN (%s, %s)",
                 (state, touch - 1, retry_at, lead_id, touch, statuses.CONTACTED, statuses.COOLDOWN))
    return "BOUNCE_SOFT"


def handle(conn, tenant_id, sender_id, dsn, now):
    """Outcome code for one DSN (no addresses in the code)."""
    if dsn.kind == "DELAYED":
        return "DSN_DELAYED"
    target = find_target(conn, tenant_id, sender_id, dsn)
    if target is None or dsn.kind == "UNKNOWN":
        return "DSN_UNMATCHED"
    if dsn.kind == "HARD":
        return hard_bounce(conn, tenant_id, target)
    return soft_bounce(conn, target, now)
