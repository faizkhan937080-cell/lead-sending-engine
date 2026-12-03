"""PR #22: the receiver's IMAP check is stored as live placement history (once per message)."""
import random
from datetime import datetime, timezone

from copy_engine.mime_builder import new_message_id
from engine import placement_probe, warmup
from engine.warmup import TOKEN_HEADER
from tests import sender_kit
from tests.helpers import add_sender
from tests.imap_fake import FakeImap

ENV = {"WARMUP_HMAC_KEY": "unit-test-key"}
NOW = datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc)


def raw(frm, token_ok=True):
    mid = new_message_id(frm)
    token = warmup.warmup_token(mid, ENV) if token_ok else "f" * 32
    return (f"From: {frm}\nMessage-ID: {mid}\n{TOKEN_HEADER}: {token}\nSubject: hi\n\nbody\n").encode()


def box_with(sender_mail, spam_mail):
    fake = FakeImap()
    fake.add("INBOX", 1, sender_mail)
    fake.add("[Gmail]/Spam", 1, spam_mail)
    return fake


def receiver_of(pg, sid):
    return {"id": sid, "email": "r@gmail.com", "provider": "gmail",
            "sender_credentials_enc": pg.execute("SELECT sender_credentials_enc FROM sender_accounts "
                                                 "WHERE id = %s", (sid,)).fetchone()[0]}


def test_inbox_and_spam_are_read_forged_tokens_ignored_and_spam_is_rescued(pg):
    a = add_sender(pg, "a@gmail.com", key=sender_kit.KEY)
    add_sender(pg, "b@gmail.com", key=sender_kit.KEY)
    fake = box_with(raw("a@gmail.com"), raw("b@gmail.com"))
    fake.add("INBOX", 2, raw("a@gmail.com", token_ok=False))
    seen, failed = placement_probe.collect([receiver_of(pg, a)], sender_kit.KEY, ENV, fake)
    assert failed == 0 and sorted(h["placement"] for h in seen[a]) == ["PRIMARY", "SPAM"]
    assert fake.folders["[Gmail]/Spam"] == [] and len(fake.folders["INBOX"]) == 3   # Not-Spam rescue
    assert placement_probe.record(pg, seen, NOW, random.Random(1))[0] == 2
    assert placement_probe.record(pg, seen, NOW, random.Random(1))[0] == 0          # stored once per message
    got = dict(pg.execute("SELECT s.email, p.placement FROM seed_placement_logs p "
                          "JOIN sender_accounts s ON s.id = p.sender_id").fetchall())
    assert got == {"a@gmail.com": "PRIMARY", "b@gmail.com": "SPAM"}                 # honest: spam stays recorded


def test_a_failed_login_is_counted_not_raised(pg):
    receiver = {"id": 1, "email": "r@gmail.com", "provider": "gmail", "sender_credentials_enc": "x"}
    assert placement_probe.collect([receiver], sender_kit.KEY, ENV, FakeImap()) == ({}, 1)


def test_rescues_and_feed_events_are_stored_without_any_address(pg):
    a = add_sender(pg, "a@gmail.com", key=sender_kit.KEY)
    add_sender(pg, "b@gmail.com", key=sender_kit.KEY)
    seen, _ = placement_probe.collect([receiver_of(pg, a)], sender_kit.KEY, ENV, box_with(raw("a@gmail.com"), raw("b@gmail.com")))
    placement_probe.record(pg, seen, NOW, random.Random(1))
    assert pg.execute("SELECT count(*) FROM seed_placement_logs WHERE rescued").fetchone()[0] == 1
    kinds = pg.execute("SELECT workflow, kind, n FROM ops_events").fetchall()
    assert ("recovery_warmup", "spam_rescued", 1) in kinds
