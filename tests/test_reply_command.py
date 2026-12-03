"""PR #27: a human reply from the dashboard is threaded, from the same mailbox, and locks the lead for good."""
from db import vault
from ops.reply_command import send_reply
from safety.suppression import add_suppression
from tests import sender_kit
from tests.helpers import Tracker
from tests.inbox_kit import one, world
from smoke_test.fakes import FakeSMTPServer

KEY = sender_kit.KEY


def setup(pg):
    sid, (lid,) = world(pg)
    pg.execute("UPDATE sender_accounts SET sender_credentials_enc = %s", (vault.encrypt("pw", key=KEY),))
    sender_kit.flags(pg)
    pg.execute("INSERT INTO approval_queue (lead_id, sender_id, latest_msg_id, from_email, intent_class, status) "
               "VALUES (%s, %s, '<r1@co1.example>', 'p1@co1.example', 'POSITIVE', 'PENDING')", (lid, sid))
    return lid, one(pg, "SELECT id FROM approval_queue")


def test_reply_is_threaded_saved_and_locks_the_lead(pg):
    lid, qid = setup(pg)
    smtp = FakeSMTPServer()
    out = send_reply(Tracker(pg), "agency_self", {"approval_id": qid, "body": "Happy to talk Wednesday."}, KEY, smtp)
    assert out == "SENT"
    assert one(pg, "SELECT status FROM leads WHERE id = %s", lid) == "HUMAN_HANDOFF"
    assert one(pg, "SELECT touch_number FROM outreach_messages WHERE touch_number >= 900") == 900
    assert one(pg, "SELECT in_reply_to FROM outreach_messages WHERE touch_number = 900") == "<r1@co1.example>"
    assert one(pg, "SELECT status FROM approval_queue WHERE id = %s", qid) == "REPLIED_BY_HUMAN"


def test_empty_suppressed_and_missing_are_refused_without_sending(pg):
    lid, qid = setup(pg)
    smtp = FakeSMTPServer()
    assert send_reply(Tracker(pg), "agency_self", {"approval_id": qid, "body": "  "}, KEY, smtp) == "EMPTY_BODY"
    assert send_reply(Tracker(pg), "agency_self", {"approval_id": 99999, "body": "hi"}, KEY, smtp) == "NOT_FOUND"
    add_suppression(pg, "agency_self", "EMAIL", "UNSUBSCRIBE", email="p1@co1.example")
    assert send_reply(Tracker(pg), "agency_self", {"approval_id": qid, "body": "hi"}, KEY, smtp) == "SUPPRESSED"
    assert one(pg, "SELECT status FROM leads WHERE id = %s", lid) != "HUMAN_HANDOFF"


def test_subject_cc_and_bcc_are_sent_with_exact_thread_headers(pg):
    lid, qid = setup(pg)
    smtp = FakeSMTPServer()
    payload = {"approval_id": qid, "body": "Sharing the link.", "subject": "Re: Quick question\r\nBcc: x@evil.example",
               "cc": "boss@co1.example", "bcc": "me@co1.example"}
    assert send_reply(Tracker(pg), "agency_self", payload, KEY, smtp) == "SENT"
    msg = smtp.messages[0]
    assert "\n" not in msg["Subject"] and msg["Bcc"] is None and msg["Cc"] == "boss@co1.example"
    assert msg["In-Reply-To"] == "<r1@co1.example>" and "<o1@gmail.example>" in msg["References"]
    assert smtp.recipients == ["p1@co1.example", "boss@co1.example", "me@co1.example"]
    assert one(pg, "SELECT subject FROM outreach_messages WHERE touch_number = 900").startswith("Re: Quick question")


def test_bad_cc_address_is_refused_before_anything_is_locked_or_sent(pg):
    lid, qid = setup(pg)
    smtp = FakeSMTPServer()
    assert send_reply(Tracker(pg), "agency_self", {"approval_id": qid, "body": "hi", "cc": "not-an-address"}, KEY, smtp) == "BAD_ADDRESS"
    assert not smtp.messages and one(pg, "SELECT status FROM leads WHERE id = %s", lid) != "HUMAN_HANDOFF"
