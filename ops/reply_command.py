"""Human reply from the dashboard (PR #27). One job: send ONE typed reply, threaded, from the SAME mailbox.

The dashboard only queues SEND_REPLY {approval_id, body}; this worker decrypts the sender login (Fernet), builds
Re: <first subject> with In-Reply-To / References, sends it, records it as a high touch number and locks the
lead to HUMAN_HANDOFF so no automated follow-up or subsequence ever mails it again. Result codes only, no text logged.
"""
import smtplib

from copy_engine.mime_builder import build_message, new_message_id
from engine import dispatch, outbox
from engine.session import session
from safety.kill_switch import is_global_send_enabled
from safety.suppression import check_suppressed
from senders import sender_state
from sync import statuses

MAX_BODY = 2000
HANDOFF_TOUCH = 900


def lock_handoff(conn, lead_id):
    conn.execute("UPDATE leads SET status = %s, next_send_at_utc = NULL, subsequence_due_utc = NULL, "
                 "hold_started_utc = NULL, updated_at = now() WHERE id = %s", (statuses.HUMAN_HANDOFF, lead_id))


def send_reply(connect_fn, tenant_id, payload, key=None, smtp_factory=None):
    """SENT, NOT_FOUND, EMPTY_BODY, SENDING_DISABLED, SUPPRESSED, NO_THREAD or NOT_SENT."""
    body = str(payload.get("body") or "").strip()[:MAX_BODY]
    if not body:
        return "EMPTY_BODY"
    with session(connect_fn, tenant_id) as conn:
        row = conn.execute("SELECT id, lead_id, sender_id, from_email, latest_msg_id FROM approval_queue "
                           "WHERE tenant_id = %s AND id = %s", (tenant_id, int(payload["approval_id"]))).fetchone()
        if row is None or row[1] is None or row[2] is None:
            return "NOT_FOUND"
        qid, lead_id, sender_id, to_addr, inbound_id = row
        sender = sender_state.load_sender(conn, sender_id)
        first_subject, parents, _ = outbox.thread_info(conn, tenant_id, lead_id)
        blocked = ("SENDING_DISABLED" if not is_global_send_enabled(conn) else
                   "SUPPRESSED" if check_suppressed(conn, tenant_id, to_addr) else
                   "NO_THREAD" if not first_subject else None)
        if blocked:
            return blocked
        lock_handoff(conn, lead_id)                                    # the human owns this lead from now on
    mid = new_message_id(sender["email"])
    msg = build_message(sender["email"], sender["display_name"], to_addr, f"Re: {first_subject}", body, mid,
                        first_subject, [*parents, inbound_id] if inbound_id else parents)
    outcome, _ = dispatch.smtp_send(sender, sender_state.password_of(sender, key), msg, smtp_factory or smtplib.SMTP)
    if outcome != "sent":
        return "NOT_SENT"
    with session(connect_fn, tenant_id) as conn:
        touch = conn.execute("SELECT coalesce(max(touch_number), %s - 1) + 1 FROM outreach_messages WHERE "
                             "tenant_id = %s AND lead_id = %s AND touch_number >= %s",
                             (HANDOFF_TOUCH, tenant_id, lead_id, HANDOFF_TOUCH)).fetchone()[0]
        conn.execute("INSERT INTO outreach_messages (tenant_id, lead_id, sender_id, touch_number, subject, body_text, "
                     "message_id_header, in_reply_to, status, counted_utc_date, sent_at_utc) VALUES "
                     "(%s, %s, %s, %s, %s, %s, %s, %s, 'SENT', (now() AT TIME ZONE 'utc')::date, now())",
                     (tenant_id, lead_id, sender_id, touch, f"Re: {first_subject}", body, mid, inbound_id))
        conn.execute("UPDATE approval_queue SET status = 'REPLIED_BY_HUMAN', read_at_utc = coalesce(read_at_utc, now()) "
                     "WHERE id = %s", (qid,))
    return "SENT"
