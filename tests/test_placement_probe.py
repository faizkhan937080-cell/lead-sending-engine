"""PR #22: the receiver's IMAP check is stored as live placement history (once per message)."""
import random

from copy_engine.mime_builder import new_message_id
from engine import placement_probe, warmup
from engine.warmup import TOKEN_HEADER
from tests import sender_kit
from tests.helpers import add_sender
from tests.imap_fake import FakeImap

ENV = {"WARMUP_HMAC_KEY": "unit-test-key"}


def raw(frm, token_ok=True):
    mid = new_message_id(frm)
    token = warmup.warmup_token(mid, ENV) if token_ok else "f" * 32
    return (f"From: {frm}\nMessage-ID: {mid}\n{TOKEN_HEADER}: {token}\nSubject: hi\n\nbody\n").encode()


def box_with(sender_mail, spam_mail):
    fake = FakeImap()
    fake.add("INBOX", 1, sender_mail)
    fake.add("[Gmail]/Spam", 1, spam_mail)
    return fake


def test_inbox_and_spam_are_read_and_forged_tokens_are_ignored(pg):
    a = add_sender(pg, "a@gmail.com", key=sender_kit.KEY)
    add_sender(pg, "b@gmail.com", key=sender_kit.KEY)
    fake = box_with(raw("a@gmail.com"), raw("b@gmail.com"))
    fake.add("INBOX", 2, raw("a@gmail.com", token_ok=False))
    receiver = {"email": "r@gmail.com", "provider": "gmail",
                "sender_credentials_enc": pg.execute("SELECT sender_credentials_enc FROM sender_accounts "
                                                     "WHERE id = %s", (a,)).fetchone()[0]}
    seen, failed = placement_probe.collect([receiver], sender_kit.KEY, ENV, fake)
    assert failed == 0 and sorted(p for _, _, p in seen) == ["PRIMARY", "SPAM"]
    assert placement_probe.record(pg, seen) == 2
    assert placement_probe.record(pg, seen) == 0                 # same messages are stored only once
    got = dict(pg.execute("SELECT s.email, p.placement FROM seed_placement_logs p "
                          "JOIN sender_accounts s ON s.id = p.sender_id").fetchall())
    assert got == {"a@gmail.com": "PRIMARY", "b@gmail.com": "SPAM"}


def test_a_failed_login_is_counted_not_raised(pg):
    receiver = {"email": "r@gmail.com", "provider": "gmail", "sender_credentials_enc": "x"}
    assert placement_probe.collect([receiver], sender_kit.KEY, ENV, FakeImap()) == ([], 1)
