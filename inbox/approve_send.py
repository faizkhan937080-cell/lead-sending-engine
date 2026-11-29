"""approve_and_send (SD2, X22, SD7). One job: send ONE approved reply, never twice.

1. Optimistic claim (SD2):  UPDATE ... WHERE action_uuid = :id AND status = 'PENDING' AND latest_msg_id = :expected
   A repeated click, a stale page or a newer reply claims nothing and sends nothing.
2. Safety: kill-switch (SD7) and suppression are checked in the same session.
3. X22: the Sent folder is checked for a reply to that message (maybe you already answered by hand).
4. SMTP. A login/throttle refusal puts the item back to PENDING; an unclear failure stays SENDING (no duplicate).
No DB session is open during IMAP or SMTP.
"""
import smtplib

from copy_engine.mime_builder import build_message, new_message_id
from engine import dispatch, outbox
from engine.session import session
from inbox.imap_fetch import ImapBox
from safety.kill_switch import is_global_send_enabled
from safety.suppression import check_suppressed
from senders import sender_state

CLAIM = ("UPDATE approval_queue SET status = 'SENDING' WHERE tenant_id = %s AND action_uuid = %s AND "
         "status = 'PENDING' AND latest_msg_id = %s RETURNING id, lead_id, sender_id, from_email, draft_body")


def _set(connect_fn, tenant_id, queue_id, status):
    with session(connect_fn, tenant_id) as conn:
        conn.execute("UPDATE approval_queue SET status = %s WHERE id = %s", (status, queue_id))
    return status


def _already_replied(sender, password, inbound_id, factory):
    """True when the Sent folder already holds a reply to this message. None if we cannot tell."""
    try:
        kwargs = {"factory": factory} if factory else {}
        box = ImapBox.open(sender["email"], sender["provider"], password, **kwargs)
    except Exception:
        return None
    try:
        hits = box.find_header("sent", "In-Reply-To", inbound_id)
        return None if hits is None else bool(hits)
    finally:
        box.close()


def approve_and_send(connect_fn, tenant_id, action_uuid, expected_msg_id, *, smtp_factory=None,
                     imap_factory=None, key=None):
    """Result code: SENT, ALREADY_DONE_OR_STALE, SENDING_DISABLED, NO_THREAD, SUPPRESSED, ALREADY_REPLIED,
    SENT_UNCONFIRMED, NOT_SENT, CHECK_FAILED."""
    with session(connect_fn, tenant_id) as conn:
        row = conn.execute(CLAIM, (tenant_id, action_uuid, expected_msg_id)).fetchone()
        if row is None:
            return "ALREADY_DONE_OR_STALE"
        qid, lead_id, sender_id, to_addr, body = row
        sender = sender_state.load_sender(conn, sender_id)
        first_subject, parents, _ = outbox.thread_info(conn, tenant_id, lead_id)
        blocked = ("SENDING_DISABLED" if not is_global_send_enabled(conn) else
                   "SUPPRESSED" if check_suppressed(conn, tenant_id, to_addr) else
                   "NO_THREAD" if not first_subject else None)
    if blocked:
        _set(connect_fn, tenant_id, qid, "SKIPPED_SUPPRESSED" if blocked == "SUPPRESSED" else "PENDING")
        return blocked
    password = sender_state.password_of(sender, key)
    seen = _already_replied(sender, password, expected_msg_id, imap_factory)
    if seen is None or seen:                                    # X22: when unsure, do not send
        _set(connect_fn, tenant_id, qid, "SKIPPED_ALREADY_REPLIED" if seen else "PENDING")
        return "ALREADY_REPLIED" if seen else "CHECK_FAILED"
    mid = new_message_id(sender["email"])
    msg = build_message(sender["email"], sender["display_name"], to_addr, f"Re: {first_subject}", body, mid,
                        first_subject, [*parents, expected_msg_id])
    outcome, _ = dispatch.smtp_send(sender, password, msg, smtp_factory or smtplib.SMTP)
    if outcome == "sent":
        _set(connect_fn, tenant_id, qid, "SENT")
        return "SENT"
    if outcome.startswith("NOT_SENT_") or outcome in ("AUTH", "THROTTLE"):
        _set(connect_fn, tenant_id, qid, "PENDING")             # provably never left
        return "NOT_SENT"
    return "SENT_UNCONFIRMED"                                   # stays SENDING: never send twice
