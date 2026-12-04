"""Human reply from the dashboard (PR #27). One job: send ONE typed reply, threaded, from the SAME mailbox.

The dashboard only queues SEND_REPLY {approval_id, body}; this worker decrypts the sender login (Fernet), builds
Re: <first subject> (or the subject the owner typed) with In-Reply-To / References and optional CC / BCC, sends it,
records it as a high touch number and locks the lead to HUMAN_HANDOFF so no automated follow-up or subsequence ever
mails it again. Result codes only, no text or address logged.
"""
import re
import smtplib

from copy_engine.mime_builder import build_message, new_message_id
from engine import ai_reply_gate, dispatch, outbox
from engine.session import session
from safety.kill_switch import is_global_send_enabled
from safety.suppression import check_suppressed
from senders import sender_state
from sync import statuses

MAX_BODY, MAX_COPIES, HANDOFF_TOUCH = 2000, 5, 900
_ADDR = re.compile(r"^[^\s@<>,;\"]+@[^\s@<>,;\"]+\.[^\s@<>,;\"]+$")


def addresses(raw):
    """Clean list of valid addresses (comma or space separated); None when any entry is invalid."""
    items = [x.strip().lower() for x in re.split(r"[,;\s]+", str(raw or "")) if x.strip()]
    return items[:MAX_COPIES] if all(_ADDR.match(x) for x in items) else None


def one_line(text, limit=200):
    return re.sub(r"[\r\n]+", " ", str(text or "")).strip()[:limit]


def lock_handoff(conn, lead_id):
    conn.execute("UPDATE leads SET status = %s, next_send_at_utc = NULL, subsequence_due_utc = NULL, "
                 "hold_started_utc = NULL, updated_at = now() WHERE id = %s", (statuses.HUMAN_HANDOFF, lead_id))


def send_reply(connect_fn, tenant_id, payload, key=None, smtp_factory=None):
    """SENT, NOT_FOUND, EMPTY_BODY, SENDING_DISABLED, SUPPRESSED, NO_THREAD or NOT_SENT."""
    body = str(payload.get("body") or "").strip()[:MAX_BODY]
    if not body:
        return "EMPTY_BODY"
    cc, bcc = addresses(payload.get("cc")), addresses(payload.get("bcc"))
    if cc is None or bcc is None:
        return "BAD_ADDRESS"
    with session(connect_fn, tenant_id) as conn:
        row = conn.execute("SELECT id, lead_id, sender_id, from_email, latest_msg_id FROM approval_queue "
                           "WHERE tenant_id = %s AND id = %s", (tenant_id, int(payload["approval_id"]))).fetchone()
        if row is None or row[1] is None or row[2] is None:
            return "NOT_FOUND"
        qid, lead_id, sender_id, to_addr, inbound_id = row
        if payload.get("auto") and not ai_reply_gate.allowed(conn, tenant_id, sender_id, qid):
            return "AI_REPLY_OFF"                                       # RB1: any switch OFF hard-blocks an AI send
        sender = sender_state.load_sender(conn, sender_id)
        first_subject, parents, _ = outbox.thread_info(conn, tenant_id, lead_id)
        blocked = ("SENDING_DISABLED" if not is_global_send_enabled(conn) else
                   "SUPPRESSED" if check_suppressed(conn, tenant_id, to_addr) else
                   "NO_THREAD" if not first_subject else None)
        if blocked:
            return blocked
        lock_handoff(conn, lead_id)                                    # the human owns this lead from now on
    mid = new_message_id(sender["email"])
    subject = one_line(payload.get("subject")) or f"Re: {first_subject}"
    msg = build_message(sender["email"], sender["display_name"], to_addr, f"Re: {first_subject}", body, mid,
                        first_subject, [*parents, inbound_id] if inbound_id else parents)
    del msg["Subject"]
    msg["Subject"] = subject
    if cc:
        msg["Cc"] = ", ".join(cc)                                       # Bcc is never a header: envelope only
    outcome, _ = dispatch.smtp_send(sender, sender_state.password_of(sender, key), msg, smtp_factory or smtplib.SMTP,
                                    [to_addr, *cc, *bcc] if (cc or bcc) else None)
    if outcome != "sent":
        return "NOT_SENT"
    with session(connect_fn, tenant_id) as conn:
        touch = conn.execute("SELECT coalesce(max(touch_number), %s - 1) + 1 FROM outreach_messages WHERE "
                             "tenant_id = %s AND lead_id = %s AND touch_number >= %s",
                             (HANDOFF_TOUCH, tenant_id, lead_id, HANDOFF_TOUCH)).fetchone()[0]
        conn.execute("INSERT INTO outreach_messages (tenant_id, lead_id, sender_id, touch_number, subject, body_text, "
                     "message_id_header, in_reply_to, status, counted_utc_date, sent_at_utc) VALUES "
                     "(%s, %s, %s, %s, %s, %s, %s, %s, 'SENT', (now() AT TIME ZONE 'utc')::date, now())",
                     (tenant_id, lead_id, sender_id, touch, subject, body, mid, inbound_id))
        conn.execute("UPDATE approval_queue SET status = 'REPLIED_BY_HUMAN', read_at_utc = coalesce(read_at_utc, now()) "
                     "WHERE id = %s", (qid,))
    return "SENT"
