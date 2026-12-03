"""Warm-up replies (PR #24). One job: queue, build and settle the short human replies between our mailboxes.

About half of the received warm-up mails (chosen from the Message-ID, so a re-scan never changes the
choice) get a reply 1-4 hours later. Nothing sleeps: the queue row carries `reply_after` and a later
scheduled run sends whatever is due, threaded with In-Reply-To / References.
"""
import hashlib
from datetime import timedelta

from copy_engine.mime_builder import build_message, new_message_id
from engine import warmup_text
from engine.warmup import TOKEN_HEADER, warmup_token

REPLY_SHARE = 50          # percent of received mails that get a reply
MIN_H, MAX_H = 1.0, 4.0
BATCH = 20


def wants_reply(message_id):
    return int(hashlib.sha256(message_id.encode()).hexdigest(), 16) % 100 < REPLY_SHARE


def enqueue(conn, replier_id, hit, now, rng, tenant_id="agency_self"):
    """Queue a reply for one received warm-up mail; True only when a new row was made."""
    if not wants_reply(hit["mid"]):
        return False
    after = now + timedelta(hours=rng.uniform(MIN_H, MAX_H))
    row = conn.execute(
        "INSERT INTO warmup_reply_queue (tenant_id, replier_sender_id, to_email, orig_message_id, "
        "orig_subject, reply_after) VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING id",
        (tenant_id, replier_id, hit["from"], hit["mid"], hit["subject"], after)).fetchone()
    return row is not None


def due(conn, now, tenant_id="agency_self"):
    """Due rows whose replier is still WARMUP/ACTIVE: [(row id, replier sender id, to, mid, subject)]."""
    return conn.execute(
        "SELECT q.id, q.replier_sender_id, q.to_email, q.orig_message_id, q.orig_subject "
        "FROM warmup_reply_queue q JOIN sender_accounts s ON s.id = q.replier_sender_id "
        "WHERE q.sent_at_utc IS NULL AND q.reply_after <= %s AND q.tenant_id = %s "
        "AND s.status IN ('WARMUP', 'ACTIVE') ORDER BY q.reply_after LIMIT %s", (now, tenant_id, BATCH)).fetchall()


def build_reply(sender, to_email, orig_mid, orig_subject, rng, env=None):
    mid = new_message_id(sender["email"])
    body = warmup_text.reply_body(rng, sender["display_name"])
    return build_message(sender["email"], sender["display_name"], to_email, f"Re: {orig_subject}", body, mid,
                         first_subject=orig_subject, parent_ids=(orig_mid,),
                         extra_headers={TOKEN_HEADER: warmup_token(mid, env)})


def mark_sent(conn, row_ids, now):
    if row_ids:
        conn.execute("UPDATE warmup_reply_queue SET sent_at_utc = %s WHERE id = ANY(%s)", (now, list(row_ids)))
