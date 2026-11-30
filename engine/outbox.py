"""Write-ahead outbox (L7, MA3). One job: the outreach_messages rows around each send.

Order per email: SENDING_LOCKED row (with the planned Message-ID and UTC counting day) is
written BEFORE SMTP. If we crash mid-send the row stays locked and the touch is never repeated.
A COPY_ERROR or SOFT_BOUNCE_RETRY row may be retried later; any other existing row blocks a duplicate.
"""
from sync.statuses import COOLDOWN, CONTACTED

_LOCK = """
INSERT INTO outreach_messages (tenant_id, lead_id, sender_id, touch_number, subject, body_text,
    message_id_header, in_reply_to, copy_angle_id, status, counted_utc_date, locked_at_utc)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'SENDING_LOCKED', %s, now())
ON CONFLICT (tenant_id, lead_id, touch_number) DO UPDATE SET subject = EXCLUDED.subject,
    body_text = EXCLUDED.body_text, message_id_header = EXCLUDED.message_id_header,
    in_reply_to = EXCLUDED.in_reply_to, copy_angle_id = EXCLUDED.copy_angle_id, sender_id = EXCLUDED.sender_id, status = 'SENDING_LOCKED', copy_error_reason = NULL,
    counted_utc_date = EXCLUDED.counted_utc_date, locked_at_utc = now()
WHERE outreach_messages.status IN ('COPY_ERROR', 'SOFT_BOUNCE_RETRY') RETURNING id"""


def write_ahead(conn, tenant_id, lead_id, sender_id, touch, draft, message_id, today, in_reply_to=None):
    """Row id, or None if this touch already exists (never send twice)."""
    row = conn.execute(_LOCK, (tenant_id, lead_id, sender_id, touch, draft.subject, draft.text,
                               message_id, in_reply_to, getattr(draft, "angle", "") or None, today)).fetchone()
    return row[0] if row else None


def reason_text(errors, touch):
    """L6 codes -> the stored reason, e.g. 'spam_word,word_count'. Codes only, never email text."""
    return ",".join(sorted({("link_in_email_1" if c == "LINK_OR_HTML" and touch == 1 else c.lower())
                            for c in errors}))[:200]


def mark_copy_error(conn, tenant_id, lead_id, sender_id, touch, errors=()):
    conn.execute(
        "INSERT INTO outreach_messages (tenant_id, lead_id, sender_id, touch_number, status, copy_error_reason) "
        "VALUES (%s, %s, %s, %s, 'COPY_ERROR', %s) ON CONFLICT (tenant_id, lead_id, touch_number) DO UPDATE "
        "SET copy_error_reason = EXCLUDED.copy_error_reason WHERE outreach_messages.status = 'COPY_ERROR'",
        (tenant_id, lead_id, sender_id, touch, reason_text(errors, touch) or None))


def advance_subsequence(conn, lead_id, next_due):
    """SD12: one subsequence email done. Next step due at next_due, or the subsequence is finished."""
    if next_due is None:
        conn.execute("UPDATE leads SET subsequence = NULL, subsequence_due_utc = NULL, "
                     "subsequence_step = subsequence_step + 1, updated_at = now() WHERE id = %s", (lead_id,))
    else:
        conn.execute("UPDATE leads SET subsequence_due_utc = %s, subsequence_step = subsequence_step + 1, "
                     "updated_at = now() WHERE id = %s", (next_due, lead_id))


def release(conn, message_row_id):
    """The message provably never left (login refused, throttled): forget the lock."""
    conn.execute("DELETE FROM outreach_messages WHERE id = %s AND status = 'SENDING_LOCKED'",
                 (message_row_id,))


def mark_sent(conn, message_row_id, sent_at):
    conn.execute("UPDATE outreach_messages SET status = 'SENT', sent_at_utc = %s WHERE id = %s",
                 (sent_at, message_row_id))


def mark_bounced(conn, message_row_id, lead_id):
    conn.execute("UPDATE outreach_messages SET status = 'BOUNCED' WHERE id = %s", (message_row_id,))
    conn.execute("UPDATE leads SET status = 'BOUNCED', next_send_at_utc = NULL, updated_at = now() "
                 "WHERE id = %s", (lead_id,))


def thread_info(conn, tenant_id, lead_id):
    """(first subject, [earlier Message-IDs oldest first], first sent time) for follow-ups."""
    rows = conn.execute(
        "SELECT subject, message_id_header, sent_at_utc FROM outreach_messages WHERE tenant_id = %s "
        "AND lead_id = %s AND status = 'SENT' AND touch_number < 100 ORDER BY touch_number", (tenant_id, lead_id)).fetchall()
    if not rows:
        return None, [], None
    return rows[0][0], [r[1] for r in rows if r[1]], rows[0][2]


def advance_lead(conn, lead_id, touch, sender_id, next_due):
    """After a successful send: schedule the next touch, or finish into the 90-day cooldown."""
    status = CONTACTED if next_due else COOLDOWN
    conn.execute(
        "UPDATE leads SET status = %s, sequence_step = %s, sticky_sender_id = %s, "
        "next_send_at_utc = %s, updated_at = now() WHERE id = %s",
        (status, touch, sender_id, next_due, lead_id))
