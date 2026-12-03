"""IMAP reply watcher (R4, X13-X17, SD11, SD21, OS2, OS3). One job: run one watch cycle per mailbox.

Per sender: (1) short DB read, (2) IMAP read of UID > watermark in INBOX, [Gmail]/All Mail and, once a
day, [Gmail]/Spam (contacted senders only), (3) one DB session that runs the 4-step pipeline, (4) drafts
and ntfy pushes AFTER the DB session is closed. Each message is processed once (inbox_seen).
"""
import hashlib
import os
import sys
from collections import Counter
from datetime import datetime, timezone

from analytics import ml_capture
from core.logger import fail, get_logger
from db.connection import connect
from engine.session import session
from inbox import approval_loop, drafts, pipeline
from inbox.collect import collect
from inbox.imap_fetch import ImapBox
from ops import event_bus, ntfy_client, ntfy_notifier, rollup_and_mirror
from psycopg.types.json import Jsonb
from senders import sender_state

log = get_logger("inbox.imap_watcher")


def _load(conn, sender_id, today):
    sender = sender_state.load_sender(conn, sender_id)
    if not sender or sender["status"] == "AUTH_PAUSED":
        return None
    state, last_spam = conn.execute("SELECT folder_uids, last_spam_check_utc_date FROM sender_accounts "
                                    "WHERE id = %s", (sender_id,)).fetchone()
    own = frozenset(r[0] for r in conn.execute("SELECT email FROM sender_accounts").fetchall())
    spam_due = last_spam != today
    emails, domains = set(), set()
    if spam_due:                                         # OS3: only people we actually contacted
        for email, domain in conn.execute("SELECT l.email_lower, l.company_domain FROM leads l WHERE EXISTS "
                                          "(SELECT 1 FROM outreach_messages m WHERE m.lead_id = l.id)").fetchall():
            emails.add(email)
            domains.add((domain or "").lower())
    return sender, state or {}, own, spam_due, emails, domains - {""}


def _msg_key(sender_id, inbound):
    ident = inbound.message_id or f"{inbound.headers.get('date', '')}|{inbound.from_addr}|{inbound.subject}"
    return hashlib.sha256(f"{sender_id}|{ident}".encode()).hexdigest()


def process_all(conn, ctx, found):
    counts = Counter()
    for _, _, inbound in found:
        key = _msg_key(ctx.sender["id"], inbound)
        mark = "INSERT INTO inbox_seen (sender_id, tenant_id, msg_key, outcome) VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING 1"
        try:
            with conn.transaction():
                if not conn.execute(mark, (ctx.sender["id"], ctx.tenant_id, key, "PENDING")).fetchone():
                    counts["DUPLICATE"] += 1
                    continue
                outcome = pipeline.process(conn, ctx, inbound)
                conn.execute("UPDATE inbox_seen SET outcome = %s WHERE sender_id = %s AND msg_key = %s",
                             (outcome, ctx.sender["id"], key))
        except Exception as exc:
            fail("inbox.imap_watcher", exc)
            outcome = "ERROR"
            conn.execute(mark, (ctx.sender["id"], ctx.tenant_id, key, outcome))
        counts[outcome] += 1
    return counts


def watch_sender(connect_fn, sender_id, tenant_id="agency_self", *, imap_factory=None, now_fn=None, env=None,
                 notifier=ntfy_client.notify, key=None):
    now_fn = now_fn or (lambda: datetime.now(timezone.utc))
    now = now_fn()
    with session(connect_fn, tenant_id) as conn:
        loaded = _load(conn, sender_id, now.date())
    if loaded is None:
        return {"stopped": "sender_unavailable"}
    sender, state, own, spam_due, emails, domains = loaded
    kwargs = {"factory": imap_factory} if imap_factory else {}
    box = ImapBox.open(sender["email"], sender["provider"], sender_state.password_of(sender, key), **kwargs)
    try:
        found, new_state = collect(box, state, own, spam_due, emails, domains, now)
        ctx = pipeline.Context(tenant_id, sender, own, now, env)
        with session(connect_fn, tenant_id) as conn:
            counts = process_all(conn, ctx, found)
            overdue = approval_loop.escalate_overdue(conn, now)
            conn.execute("UPDATE sender_accounts SET folder_uids = %s, last_seen_uid = %s, "
                         "last_spam_check_utc_date = CASE WHEN %s THEN %s ELSE last_spam_check_utc_date END "
                         "WHERE id = %s", (Jsonb(new_state), new_state.get("INBOX", {}).get("uid", 0),
                                           spam_due, now.date(), sender_id))
        saved = [(qid, drafts.append_draft(box, to, sender["email"], subj, body, mid, now))
                 for qid, to, subj, body, mid in ctx.drafts]
    finally:
        box.close()
    with session(connect_fn, tenant_id) as conn:
        for qid, uid in saved:
            if uid:
                conn.execute("UPDATE approval_queue SET gmail_draft_uid = %s WHERE id = %s", (uid, qid))
    for text, priority in ctx.alerts:
        notifier("Reply to review", text, priority, env=env, click=ntfy_notifier.INBOX_URL)
    if overdue:
        notifier("Approvals overdue", f"{overdue} reply approval(s) are past the 30 minute SLA.", 5, env=env)
    event_bus.publish("inbound_processed", processed=sum(counts.values()))
    log.info("watch done", **{k.lower(): v for k, v in counts.items()})
    return dict(counts)


def main(env=None, connect_fn=connect, **kw):
    env = os.environ if env is None else env
    tenant = env.get("TENANT_ID", "agency_self")
    handler = rollup_and_mirror.attach(connect_fn, tenant)       # OS4: refresh the rollup per batch
    try:
        with session(connect_fn, tenant) as conn:
            ids = [r[0] for r in conn.execute("SELECT id FROM sender_accounts WHERE status NOT IN ('AUTH_PAUSED', 'REMOVED') "
                                              "ORDER BY id").fetchall()]
        for sender_id in ids:
            try:
                watch_sender(connect_fn, sender_id, tenant, env=env, **kw)
            except Exception as exc:                    # one broken mailbox never stops the others
                fail("inbox.imap_watcher", exc)
    except Exception as exc:
        fail("inbox.imap_watcher", exc)
        return 1
    finally:
        event_bus.unsubscribe(rollup_and_mirror.EVENT, handler)
    ml_capture.safe_sweep(connect_fn, tenant, env)
    return 0


if __name__ == "__main__":
    sys.exit(main())
