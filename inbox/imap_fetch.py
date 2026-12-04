"""IMAP access for the watcher (R4, OS3, X15, X22). One job: talk to one mailbox, read-only by default.

Fetches only UID > watermark. Headers first (BODY.PEEK[HEADER.FIELDS], about 1 KB), then at most 20 KB of
the body. Nothing is ever marked as read. Folder names differ per provider (see FOLDERS).
"""
import email
import imaplib
import re
from datetime import timedelta

from inbox.mime_decode import MAX_BODY_BYTES
from senders.auth_adapter import SOCKET_TIMEOUT_S, profile_for

GMAIL = {"inbox": "INBOX", "all": "[Gmail]/All Mail", "spam": "[Gmail]/Spam",
         "drafts": "[Gmail]/Drafts", "sent": "[Gmail]/Sent Mail"}
FOLDERS = {"gmail": GMAIL, "google_workspace": GMAIL,
           "zoho": {"inbox": "INBOX", "all": None, "spam": "Spam", "drafts": "Drafts", "sent": "Sent"},
           "yahoo": {"inbox": "INBOX", "all": None, "spam": "Bulk", "drafts": "Draft", "sent": "Sent"}}
HEADER_FIELDS = ("FROM SUBJECT MESSAGE-ID IN-REPLY-TO REFERENCES AUTO-SUBMITTED PRECEDENCE "
                 "X-AUTO-RESPONSE-SUPPRESS RETURN-PATH LIST-UNSUBSCRIBE LIST-ID FEEDBACK-ID X-CAMPAIGN-ID "
                 "X-SG-EID X-MC-USER X-WARMUP-TOKEN X-MAILER CONTENT-TYPE")
_UID = re.compile(rb"UID (\d+)")
_LABELS = re.compile(rb"X-GM-LABELS \((.*?)\)")


class ImapBox:
    def __init__(self, imap, provider):
        self.imap, self.provider = imap, str(provider).lower()
        self.names = FOLDERS.get(self.provider, FOLDERS["zoho"])
        self.is_gmail = self.provider in ("gmail", "google_workspace")

    @classmethod
    def open(cls, sender_email, provider, password, factory=imaplib.IMAP4_SSL):
        _, host = profile_for(provider, sender_email)
        imap = factory(host, 993, timeout=SOCKET_TIMEOUT_S)
        imap.login(sender_email, password)
        return cls(imap, provider)

    def select(self, kind):
        """UIDVALIDITY (int) of the folder, or None when this mailbox has no such folder."""
        name = self.names.get(kind)
        if not name:
            return None
        status, _ = self.imap.select(f'"{name}"', readonly=True)
        if status != "OK":
            return None
        _, value = self.imap.response("UIDVALIDITY")
        return int(value[0]) if value and value[0] else 0

    def _search(self, criteria):
        status, data = self.imap.uid("SEARCH", None, criteria)
        return [int(x) for x in (data[0] or b"").split()] if status == "OK" and data else []

    def new_uids(self, after_uid, now=None, first_run_days=14):
        """UIDs above the watermark, oldest first. A brand-new watermark only looks back 14 days."""
        if after_uid <= 0 and now is not None:
            since = (now - timedelta(days=first_run_days)).strftime("%d-%b-%Y")
            return sorted(self._search(f"SINCE {since}"))
        return sorted(u for u in self._search(f"UID {after_uid + 1}:*") if u > after_uid)

    def _fetch(self, uid, items):
        status, data = self.imap.uid("FETCH", str(uid), items)
        if status != "OK":
            return b"", b""
        for part in data or []:
            if isinstance(part, tuple):
                return part[0], part[1]
        return b"", b""

    def peek_headers(self, uid):
        """(headers dict with lower-case keys, labels tuple). About 1 KB per message (R4)."""
        label = "X-GM-LABELS " if self.is_gmail else ""
        meta, raw = self._fetch(uid, f"({label}BODY.PEEK[HEADER.FIELDS ({HEADER_FIELDS})])")
        msg = email.message_from_bytes(raw)
        labels = _LABELS.search(meta)
        names = tuple(x.strip('"') for x in labels.group(1).decode("utf-8", "replace").split()) if labels else ()
        return {k.lower(): str(v) for k, v in msg.items()}, names

    def fetch_raw(self, uid):
        """At most MAX_BODY_BYTES of the message (R4)."""
        return self._fetch(uid, f"(BODY.PEEK[]<0.{MAX_BODY_BYTES}>)")[1]

    def find_header(self, kind, header, value):
        """UIDs in a folder whose header equals value (Sent-folder lookups, X15 / X22)."""
        if self.select(kind) is None:
            return None
        return self._search(f'HEADER {header} "{value}"')

    def mark(self, kind, uid, flagged=False):
        """Positive signals on one of OUR warm-up mails: read (\\Seen), and sometimes starred (\\Flagged)."""
        name = self.names.get(kind)
        if not name or self.imap.select(f'"{name}"')[0] != "OK":
            return False
        flags = "(\\Seen \\Flagged)" if flagged else "(\\Seen)"
        return self.imap.uid("STORE", str(uid), "+FLAGS", flags)[0] == "OK"

    def rescue(self, uid, flagged=False):
        """Not-Spam rescue: mark read (and maybe star), copy one message from Spam to INBOX, remove it from Spam."""
        name = self.names.get("spam")
        if not name or self.imap.select(f'"{name}"')[0] != "OK":
            return False
        self.imap.uid("STORE", str(uid), "+FLAGS", "(\\Seen \\Flagged)" if flagged else "(\\Seen)")
        if self.imap.uid("COPY", str(uid), f'"{self.names["inbox"]}"')[0] != "OK":
            return False
        self.imap.uid("STORE", str(uid), "+FLAGS", "(\\Deleted)")
        self.imap.expunge()
        return True

    def append_draft(self, raw_bytes, now):
        name = self.names["drafts"]
        status, data = self.imap.append(f'"{name}"', "\\Draft", None, raw_bytes)
        return status, data

    def close(self):
        try:
            self.imap.logout()
        except Exception:
            pass
