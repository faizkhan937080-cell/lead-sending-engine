"""Auto-pause (PR #22). One job: stop a WARMUP/ACTIVE mailbox the moment its spam or bounce rate is too high.

Limits come from the immutable safety_guard (imported, never edited). A breach moves the mailbox to
AUTO_PAUSED and writes the reason to admin_audit_log. Only the owner can bring it back (dashboard).
"""
from datetime import timedelta

from psycopg.types.json import Jsonb

from engine import graduation
from safety.safety_guard import MAX_BOUNCE_RATE, MAX_SPAM_RATE

WATCHED = ("WARMUP", "ACTIVE")
PLACEMENT_WINDOW, MIN_PLACEMENT_SAMPLE = 20, 5     # last 20 live checks, at least 5 before judging
BOUNCE_WINDOW_DAYS, MIN_SENT_FOR_BOUNCE = 7, 20
WARMUP_MIN_CHECKS, WARMUP_MAX_SPAM = 10, 0.50      # PR #40: warm-up stage only; ACTIVE keeps MAX_SPAM_RATE


def spam_rate(conn, sender_id):
    """(spam share, checks) over the most recent live placement checks."""
    rows = conn.execute("SELECT placement FROM seed_placement_logs WHERE sender_id = %s "
                        "ORDER BY tested_at_utc DESC, id DESC LIMIT %s", (sender_id, PLACEMENT_WINDOW)).fetchall()
    total = len(rows)
    return (sum(r[0] == "SPAM" for r in rows) / total if total else 0.0), total


def bounce_rate(conn, sender_id, now):
    """(bounce share, sends) over the last 7 days of cold sends."""
    since = now - timedelta(days=BOUNCE_WINDOW_DAYS)
    bounced, sent = conn.execute(
        "SELECT count(*) FILTER (WHERE status = 'BOUNCED'), count(*) FROM outreach_messages "
        "WHERE sender_id = %s AND status IN ('SENT', 'BOUNCED') AND sent_at_utc >= %s",
        (sender_id, since)).fetchone()
    return (bounced / sent if sent else 0.0), sent


def breach(conn, sender_id, now, status="ACTIVE"):
    """Reason text when a limit is crossed, else None. Too little data is never a breach.

    PR #40: ACTIVE keeps the strict safety_guard spam limit. WARMUP (internal peer mail only) is judged at 50% and
    only after 10 checks; below that it stays in WARMUP at a recovery pace (engine/warmup.py), never paused for spam.
    """
    spam, checks = spam_rate(conn, sender_id)
    if status == "WARMUP":
        if checks >= WARMUP_MIN_CHECKS and spam > WARMUP_MAX_SPAM:
            return f"WARMUP_SPAM_RATE {spam:.3f} over {checks} checks (limit {WARMUP_MAX_SPAM})"
    elif checks >= MIN_PLACEMENT_SAMPLE and spam > MAX_SPAM_RATE:
        return f"SPAM_RATE {spam:.3f} over {checks} checks (limit {MAX_SPAM_RATE})"
    bounce, sent = bounce_rate(conn, sender_id, now)
    if sent >= MIN_SENT_FOR_BOUNCE and bounce >= MAX_BOUNCE_RATE:
        return f"BOUNCE_RATE {bounce:.3f} over {sent} sends (limit {MAX_BOUNCE_RATE})"
    return None


def sweep(conn, now, tenant_id="agency_self"):
    """Pause every breaching WARMUP/ACTIVE mailbox; returns {sender_id: reason}."""
    paused = {}
    rows = conn.execute("SELECT id, status FROM sender_accounts WHERE status = ANY(%s) "
                        "AND (%s::text IS NULL OR tenant_id = %s) ORDER BY id",
                        (list(WATCHED), tenant_id, tenant_id)).fetchall()
    for sender_id, old_status in rows:
        reason = breach(conn, sender_id, now, old_status)
        if not reason:
            continue
        conn.execute("UPDATE sender_accounts SET status = 'AUTO_PAUSED', updated_at = now() WHERE id = %s",
                     (sender_id,))
        conn.execute("INSERT INTO admin_audit_log (tenant_id, actor_email, action, target_id, metadata_json) "
                     "VALUES (%s, 'system', 'AUTO_PAUSE', %s, %s)",
                     (tenant_id or "agency_self", str(sender_id), Jsonb({"reason": reason, "was": old_status})))
        paused[sender_id] = reason
    graduation.refresh_pass(conn, tenant_id)          # PR #25: keep verified_placement_pass current
    return paused
