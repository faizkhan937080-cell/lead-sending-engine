from datetime import datetime, timezone

import pytest

from adapters import google_drive
from inbox import imap_watcher
from inbox.imap_fetch import ImapBox
from tests import sender_kit
from tests.helpers import add_sender
from tests.imap_fake import FakeImap
from tests.mail_kit import raw

NOW = datetime(2026, 3, 10, 15, 0, tzinfo=timezone.utc)


def box(imap, provider="gmail"):
    return ImapBox(imap, provider)


def test_select_returns_none_for_a_missing_folder_and_uidvalidity_otherwise():
    b = box(FakeImap({"INBOX": []}, validity=7))
    assert b.select("inbox") == 7 and b.select("spam") is None and b.select("all") is None


def test_providers_without_all_mail_have_no_all_mail_folder():
    assert box(FakeImap({"INBOX": []}), "zoho").select("all") is None
    assert box(FakeImap({"Spam": []}), "zoho").select("spam") == 1


def test_new_uids_ignores_the_imap_star_quirk_and_the_watermark_itself():
    imap = FakeImap({"INBOX": [(4, raw("a@b.example", "c@d.example", "x", "y"), ())]})
    b = box(imap)
    b.select("inbox")
    assert b.new_uids(4) == [] and b.new_uids(3) == [4] and b.new_uids(0, NOW) == [4]


def test_gmail_labels_are_read_with_the_header_peek_and_other_providers_skip_them():
    imap = FakeImap({"INBOX": [(1, raw("a@b.example", "c@d.example", "x", "y"), ("CATEGORY_PROMOTIONS",))]})
    b = box(imap)
    b.select("inbox")
    headers, labels = b.peek_headers(1)
    assert labels == ("CATEGORY_PROMOTIONS",) and headers["subject"] == "x"
    z = box(imap, "zoho")
    z.select("inbox")
    assert z.peek_headers(1)[1] == ()


def test_find_header_searches_the_sent_folder_and_reports_a_missing_folder_as_none():
    imap = FakeImap({"[Gmail]/Sent Mail": [(2, b"Message-ID: <m@x.example>\n\nhi", ())]})
    b = box(imap)
    assert b.find_header("sent", "Message-ID", "<m@x.example>") == [2]
    assert b.find_header("sent", "Message-ID", "<other@x.example>") == []
    assert box(FakeImap({})).find_header("sent", "Message-ID", "x") is None


def test_open_uses_the_provider_host_and_refuses_microsoft():
    hosts = []
    class Spy(FakeImap):
        def __call__(self, host, port, timeout=None):
            hosts.append((host, port, timeout))
            return self
    ImapBox.open("a@gmail.example", "gmail", "pw", factory=Spy())
    assert hosts == [("imap.gmail.com", 993, 20)]
    with pytest.raises(ValueError):
        ImapBox.open("a@outlook.com", "gmail", "pw", factory=Spy())


def test_main_one_broken_mailbox_does_not_stop_the_next_one(pg, pg_factory, monkeypatch):
    first = add_sender(pg, "a@gmail.example", key=sender_kit.KEY)
    second = add_sender(pg, "b@gmail.example", key=sender_kit.KEY)
    seen = []
    def fake_watch(connect_fn, sender_id, tenant, **kw):
        seen.append(sender_id)
        if sender_id == first:
            raise OSError("login failed")
    monkeypatch.setattr(imap_watcher, "watch_sender", fake_watch)
    assert imap_watcher.main({}, pg_factory) == 0 and seen == [first, second]


def test_main_skips_auth_paused_senders(pg, pg_factory, monkeypatch):
    add_sender(pg, "a@gmail.example", status="AUTH_PAUSED", key=sender_kit.KEY)
    ok = add_sender(pg, "b@gmail.example", key=sender_kit.KEY)
    seen = []
    monkeypatch.setattr(imap_watcher, "watch_sender", lambda c, sid, t, **kw: seen.append(sid))
    imap_watcher.main({}, pg_factory)
    assert seen == [ok]


def test_open_spreadsheet_sets_the_15s_timeout_and_opens_by_id():
    calls = {}
    class Client:
        def set_timeout(self, s): calls["timeout"] = s
        def open_by_key(self, key): calls["key"] = key; return "SHEET"
    out = google_drive.open_spreadsheet({"GOOGLE_SERVICE_ACCOUNT_JSON": "{}", "SENDING_MIRROR_SHEET_ID": "abc"},
                                        "SENDING_MIRROR_SHEET_ID", client_factory=lambda info: Client())
    assert out == "SHEET" and calls == {"timeout": 15, "key": "abc"}
