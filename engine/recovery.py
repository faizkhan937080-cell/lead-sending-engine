"""Crash recovery (X15, MA3). One job: settle outreach rows stuck in SENDING_LOCKED for more than 45 minutes.

The Sent folder is the truth. Our Message-ID found there -> the email left: mark SENT and schedule the next
touch. Absent in an auto-saving mailbox -> it never left: delete the lock so the touch is picked again, and
give back the daily count only if it was counted on the sender's current UTC day (no double counting).
A mailbox that does NOT auto-save Sent can prove nothing, so its rows stay locked and are reported.
"""
import random
from collections import Counter
from datetime import timedelta

from copy_engine import schedule
from engine import outbox
from engine.session import session
from inbox.imap_fetch import ImapBox
from senders import sender_state

STUCK_AFTER = timedelta(minutes=45)


def stuck_rows(conn, now):
    return conn.execute(
        "SELECT m.id, m.lead_id, m.sender_id, m.touch_number, m.message_id_header, m.counted_utc_date, "
        "m.locked_at_utc, l.lead_score FROM outreach_messages m JOIN leads l ON l.id = m.lead_id "
        "WHERE m.status = 'SENDING_LOCKED' AND m.locked_at_utc < %s ORDER BY m.id", (now - STUCK_AFTER,)).fetchall()


def _in_sent(sender, password, message_id, factory):
    kwargs = {"factory": factory} if factory else {}
    box = ImapBox.open(sender["email"], sender["provider"], password, **kwargs)
    try:
        hits = box.find_header("sent", "Message-ID", message_id)
        return None if hits is None else bool(hits)
    finally:
        box.close()


def _mark_sent(conn, tenant_id, row, rng):
    row_id, lead_id, sender_id, touch, _, _, locked_at, score = row
    outbox.mark_sent(conn, row_id, locked_at)
    first = locked_at if touch == 1 else outbox.thread_info(conn, tenant_id, lead_id)[2]
    outbox.advance_lead(conn, lead_id, touch, sender_id, schedule.next_send_at(first, touch + 1, score, rng))


def _release(conn, row):
    row_id, _, sender_id, _, _, counted, _, _ = row
    outbox.release(conn, row_id)
    current = conn.execute("SELECT counted_utc_date FROM sender_accounts WHERE id = %s", (sender_id,)).fetchone()
    if current and current[0] == counted:
        sender_state.bump_count(conn, sender_id, -1)


def reconcile(connect_fn, tenant_id, now, *, imap_factory=None, key=None, rng=None):
    """Counts of what happened to each stuck row."""
    rng, counts, senders = rng or random.Random(), Counter(), {}
    with session(connect_fn, tenant_id) as conn:
        rows = stuck_rows(conn, now)
        for row in rows:
            if row[2] not in senders:
                senders[row[2]] = sender_state.load_sender(conn, row[2])
    verdicts = {}
    for row in rows:                                       # IMAP only, no DB session open
        sender = senders[row[2]]
        try:
            found = _in_sent(sender, sender_state.password_of(sender, key), row[4], imap_factory)
        except Exception:
            found = None
        verdicts[row[0]] = found if found or sender["auto_saves_sent"] else None
    with session(connect_fn, tenant_id) as conn:
        for row in rows:
            verdict = verdicts[row[0]]
            if verdict is True:
                _mark_sent(conn, tenant_id, row, rng)
            elif verdict is False:
                _release(conn, row)
            counts["recovered_sent" if verdict else "released" if verdict is False else "still_locked"] += 1
    return dict(counts)
