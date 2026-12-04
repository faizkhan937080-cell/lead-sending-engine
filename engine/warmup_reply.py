"""Warm-up replies (PR #24, PR #38). One job: queue, build and settle the short human replies between our mailboxes.

35-45% of received warm-up mails (a stable per-mail choice, never 100%) get a threaded reply 1-4 hours later; 15-20% of
those replies get one short follow-up from the original sender (a two-turn thread). Nothing sleeps: a queue row carries
`reply_after` and any later tick sends whatever is due, independent of the daily fresh-send quota.
"""
import hashlib
from datetime import timedelta

from copy_engine.mime_builder import build_message, new_message_id
from engine import warmup_plan, warmup_text
from engine.warmup import TOKEN_HEADER, warmup_token

MIN_H, MAX_H = 1.0, 4.0
FOLLOW_MIN, FOLLOW_MAX = 0.5, 2.0
BATCH = 20


def _h(tag, mid):
    return int(hashlib.sha256(f"{tag}|{mid}".encode()).hexdigest()[:12], 16)


def wants_reply(message_id):
    """35-45% of mails (the exact share is itself drawn per mail, so the mix never looks fixed)."""
    return _h("r", message_id) % 100 < 35 + _h("rs", message_id) % 11


def wants_followup(reply_message_id):
    """15-20% of our replies are answered by one more short note."""
    return _h("f", reply_message_id) % 100 < 15 + _h("fs", reply_message_id) % 6


def enqueue(conn, replier_id, hit, now, rng, tenant_id="agency_self", kind="REPLY", root=None):
    """Queue one reply (or follow-up); True only when a new row was made."""
    if kind == "REPLY" and not wants_reply(hit["mid"]):
        return False
    lo, hi = (MIN_H, MAX_H) if kind == "REPLY" else (FOLLOW_MIN, FOLLOW_MAX)
    row = conn.execute(
        "INSERT INTO warmup_reply_queue (tenant_id, replier_sender_id, to_email, orig_message_id, orig_subject, "
        "reply_after, kind, root_message_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING id",
        (tenant_id, replier_id, hit["from"], hit["mid"], hit["subject"], now + timedelta(hours=rng.uniform(lo, hi)),
         kind, root)).fetchone()
    return row is not None


def due(conn, now, tenant_id="agency_self"):
    """Due rows whose sender is still WARMUP/ACTIVE: [(row id, sender id, to, parent mid, subject, kind, root mid)]."""
    return conn.execute(
        "SELECT q.id, q.replier_sender_id, q.to_email, q.orig_message_id, q.orig_subject, q.kind, q.root_message_id "
        "FROM warmup_reply_queue q JOIN sender_accounts s ON s.id = q.replier_sender_id "
        "WHERE q.sent_at_utc IS NULL AND q.reply_after <= %s AND q.tenant_id = %s "
        "AND s.status IN ('WARMUP', 'ACTIVE') ORDER BY q.reply_after LIMIT %s", (now, tenant_id, BATCH)).fetchall()


def build_reply(sender, to_email, orig_mid, orig_subject, rng, env=None, kind="REPLY", root=None):
    mid = new_message_id(sender["email"])
    body = (warmup_text.reply_body if kind == "REPLY" else warmup_text.followup_body)(rng, sender["display_name"])
    return build_message(sender["email"], sender["display_name"], to_email, f"Re: {orig_subject}", body, mid,
                         first_subject=orig_subject, parent_ids=tuple(x for x in (root, orig_mid) if x),
                         extra_headers={TOKEN_HEADER: warmup_token(mid, env)})


def mark_sent(conn, sent, now, rng=None, tenant_id="agency_self"):
    """sent = [(row id, message id of what we sent)]. Stamps rows, writes the telemetry ledger, queues follow-ups."""
    if not sent:
        return 0
    ids = {e.lower(): i for i, e in conn.execute("SELECT id, email FROM sender_accounts WHERE tenant_id = %s", (tenant_id,))}
    conn.execute("UPDATE warmup_reply_queue SET sent_at_utc = %s WHERE id = ANY(%s)", (now, [r for r, _ in sent]))
    follow = 0
    for row_id, mid in sent:
        sender_id, to, kind, subject, root = conn.execute(
            "SELECT replier_sender_id, to_email, kind, orig_subject, orig_message_id FROM warmup_reply_queue WHERE id = %s",
            (row_id,)).fetchone()
        peer = ids.get(to.lower())
        warmup_plan.record(conn, tenant_id, sender_id, peer, kind, now.date())
        if kind == "REPLY" and peer and rng is not None and wants_followup(mid):
            sender_email = next((e for e, i in ids.items() if i == sender_id), None)
            if sender_email:
                follow += enqueue(conn, peer, {"from": sender_email, "mid": mid, "subject": subject}, now, rng,
                                  tenant_id, "FOLLOWUP", root)
    return follow
