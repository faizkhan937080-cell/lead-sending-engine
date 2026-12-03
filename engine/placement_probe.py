"""Live placement probe (PR #22). One job: see where OUR warm-up mails land in a peer's mailbox.

A receiver mailbox is opened over IMAP (outside any DB session). Mail carrying a valid X-Warmup-Token is
read from INBOX and Spam; the folder it sits in is the placement of the SENDER, stored once per message.
"""
from email.utils import parseaddr

from engine import seed_test
from engine.warmup import TOKEN_HEADER, is_warmup_message
from inbox.imap_fetch import ImapBox
from senders import sender_state

MAX_PER_FOLDER = 40


def scan_box(box, env=None):
    """[(from_email, message_id, placement)] for valid warm-up mails in INBOX and Spam."""
    found = []
    for kind in ("inbox", "spam"):
        uids = box.find_header(kind, TOKEN_HEADER, "") or []
        for uid in uids[-MAX_PER_FOLDER:]:
            headers, labels = box.peek_headers(uid)
            mid, token = headers.get("message-id", ""), headers.get(TOKEN_HEADER.lower())
            if not mid or not is_warmup_message(mid, token, env):
                continue
            placement = seed_test.classify_folder(kind, " ".join(labels))
            found.append((parseaddr(headers.get("from", ""))[1].lower(), mid, placement))
    return found


def collect(receivers, key=None, env=None, imap_factory=None):
    """Open each receiver once (no DB open). Returns (observations, failed_logins)."""
    seen, failed = [], 0
    for sender in receivers:
        try:
            kwargs = {"factory": imap_factory} if imap_factory else {}
            box = ImapBox.open(sender["email"], sender["provider"], sender_state.password_of(sender, key), **kwargs)
        except Exception:
            failed += 1
            continue
        try:
            seen += scan_box(box, env)
        except Exception:
            failed += 1
        finally:
            box.close()
    return seen, failed


def record(conn, observations, tenant_id="agency_self"):
    """Store each observation against the sender that sent it; returns how many were new."""
    ids = {e.lower(): i for i, e in conn.execute("SELECT id, email FROM sender_accounts WHERE tenant_id = %s",
                                         (tenant_id,)).fetchall()}
    new = 0
    for from_email, mid, placement in observations:
        if from_email in ids:
            new += seed_test.record_placement(conn, ids[from_email], from_email.split("@")[-1], placement,
                                              mid) is not None
    return new
