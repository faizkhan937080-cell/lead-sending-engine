"""Live placement probe (PR #22, #24). One job: see where OUR warm-up mails land in a peer's mailbox.

A receiver mailbox is opened over IMAP (outside any DB session). Mail carrying a valid X-Warmup-Token is
read from INBOX and Spam; the folder it sits in is the placement of the SENDER, stored once per message.
A warm-up mail found in Spam is first recorded as SPAM (honest data), then rescued to INBOX (Not Spam).
Mailboxes are opened with a random 15-45 s pause between them.
"""
import hashlib
import random
from email.utils import parseaddr

from engine import ops_events, seed_test, warmup_reply
from engine.jitter import Jitter
from engine.warmup import TOKEN_HEADER, is_warmup_message
from inbox.imap_fetch import ImapBox
from senders import sender_state

MAX_PER_FOLDER = 40
STAR_SHARE = 35               # percent of received warm-up mail that gets a star


def scan_box(box, env=None):
    """[{from, mid, subject, placement}] for valid warm-up mails; Spam hits are moved to INBOX afterwards."""
    found = []
    for kind in ("inbox", "spam"):
        uids = box.find_header(kind, TOKEN_HEADER, "") or []
        for uid in uids[-MAX_PER_FOLDER:]:
            headers, labels = box.peek_headers(uid)
            mid, token = headers.get("message-id", ""), headers.get(TOKEN_HEADER.lower())
            if not mid or not is_warmup_message(mid, token, env):
                continue
            star = int(hashlib.sha256(mid.encode()).hexdigest()[:8], 16) % 100 < STAR_SHARE
            rescued = kind == "spam" and box.rescue(uid, star)
            if kind == "inbox":
                box.mark("inbox", uid, star)                       # read, ~35% starred: positive engagement
            found.append({"from": parseaddr(headers.get("from", ""))[1].lower(), "mid": mid,
                          "subject": headers.get("subject", "hello"),
                          "placement": seed_test.classify_folder(kind, " ".join(labels)), "uid": uid,
                          "rescued": rescued})
    return found


def collect(receivers, key=None, env=None, imap_factory=None, jitter=None):
    """Open each receiver once (no DB open). Returns ({receiver id: hits}, failed_logins)."""
    seen, failed, jitter = {}, 0, jitter or Jitter()
    for sender in receivers:
        jitter.wait()
        try:
            kwargs = {"factory": imap_factory} if imap_factory else {}
            box = ImapBox.open(sender["email"], sender["provider"], sender_state.password_of(sender, key), **kwargs)
        except Exception:
            failed += 1
            continue
        try:
            seen[sender["id"]] = scan_box(box, env)
        except Exception:
            failed += 1
        finally:
            box.close()
    return seen, failed


def record(conn, seen, now, rng=None, tenant_id="agency_self"):
    """Store each hit against the sender that sent it and queue replies; returns (new checks, replies queued)."""
    rng = rng or random.Random()
    ids = {e.lower(): i for i, e in conn.execute("SELECT id, email FROM sender_accounts WHERE tenant_id = %s",
                                                 (tenant_id,)).fetchall()}
    new = queued = 0
    for receiver_id, hits in seen.items():
        for hit in hits:
            if hit["from"] not in ids:
                continue
            made = seed_test.record_placement(conn, ids[hit["from"]], hit["from"].split("@")[-1],
                                              hit["placement"], hit["mid"], hit["rescued"])
            new += made is not None
            if made is not None and hit["rescued"]:
                ops_events.emit(conn, "recovery_warmup", "spam_rescued", 1, ids[hit["from"]], tenant_id)
            queued += warmup_reply.enqueue(conn, receiver_id, hit, now, rng, tenant_id)
    return new, queued
