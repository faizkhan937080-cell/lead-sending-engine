"""Mailbox reader (R4, OS3). One job: new mail from INBOX, [Gmail]/All Mail and (daily) Spam.

Only UID > watermark is read. Headers are peeked first (about 1 KB); our own mail, warm-up mail and
obvious bulk mail are skipped before the body (max 20 KB) is downloaded. Spam is read once a day and
only for people / domains we actually contacted. Returns the new per-folder watermarks.
"""
from email.utils import parseaddr

from inbox import filters, mime_decode, pipeline

MAX_PER_FOLDER = 100
KEYS = (("inbox", "INBOX"), ("all", "ALL_MAIL"), ("spam", "SPAM"))


def collect(box, state, own, spam_due, emails, domains, now):
    """Read new mail from every folder: ([(key, uid, Inbound)], new watermark state)."""
    found, new_state = [], dict(state)
    for kind, key in KEYS:
        if kind == "spam" and not spam_due:
            continue
        validity = box.select(kind)
        if validity is None:
            continue
        mark = state.get(key, {})
        last = mark.get("uid", 0) if mark.get("v") == validity else 0
        top = last
        for uid in box.new_uids(last, now)[:MAX_PER_FOLDER]:
            top = max(top, uid)
            headers, labels = box.peek_headers(uid)
            from_addr = parseaddr(headers.get("from", ""))[1].lower()
            if filters.cheap_skip(headers, from_addr, own, pipeline._is_warmup, headers.get("message-id", "")):
                continue
            if kind == "spam" and from_addr not in emails and from_addr.rsplit("@", 1)[-1] not in domains:
                continue
            found.append((key, uid, mime_decode.decode(box.fetch_raw(uid), labels)))
        new_state[key] = {"uid": top, "v": validity}
    return found, new_state


