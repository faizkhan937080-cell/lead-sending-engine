import smtplib

from db import vault
from inbox import approve_send
from safety.suppression import add_suppression
from tests import sender_kit
from tests.helpers import Tracker
from tests.imap_fake import FakeImap
from tests.inbox_kit import one, world
from smoke_test.fakes import FakeSMTPServer

KEY = sender_kit.KEY


def setup(pg, status="PENDING"):
    sid, (lid,) = world(pg)
    pg.execute("UPDATE sender_accounts SET sender_credentials_enc = %s", (
        vault.encrypt("pw", key=KEY),))
    sender_kit.flags(pg)
    pg.execute("INSERT INTO approval_queue (lead_id, sender_id, latest_msg_id, from_email, intent_class, draft_body, "
               "status, sla_due_at_utc) VALUES (%s, %s, '<r1@co1.example>', 'p1@co1.example', 'POSITIVE', "
               "'Thanks, call Wednesday?', %s, now())", (lid, sid, status))
    return sid, lid, str(one(pg, "SELECT action_uuid FROM approval_queue"))


def go(pg, uuid, msg="<r1@co1.example>", smtp=None, imap=None):
    smtp = smtp or FakeSMTPServer()
    imap = imap or FakeImap({"[Gmail]/Sent Mail": []})
    out = approve_send.approve_and_send(Tracker(pg), "agency_self", uuid, msg, smtp_factory=smtp,
                                        imap_factory=imap, key=KEY)
    return out, smtp


def status(pg):
    return one(pg, "SELECT status FROM approval_queue")


def test_sd2_approve_sends_once_and_threads_the_reply(pg):
    sid, lid, uuid = setup(pg)
    out, smtp = go(pg, uuid)
    assert out == "SENT" and status(pg) == "SENT" and len(smtp.messages) == 1
    msg = smtp.messages[0]
    assert msg["To"] == "p1@co1.example" and msg["Subject"] == "Re: Quick question"
    assert msg["In-Reply-To"] == "<r1@co1.example>" and "<o1@gmail.example>" in msg["References"]
    assert "Thanks, call Wednesday?" in msg.get_content()


def test_sd2_second_click_with_the_same_action_uuid_sends_nothing(pg):
    sid, lid, uuid = setup(pg)
    go(pg, uuid)
    out, smtp = go(pg, uuid)
    assert out == "ALREADY_DONE_OR_STALE" and smtp.messages == []


def test_sd2_optimistic_lock_rejects_a_stale_latest_msg_id(pg):
    sid, lid, uuid = setup(pg)
    out, smtp = go(pg, uuid, msg="<an-older-reply@co1.example>")
    assert out == "ALREADY_DONE_OR_STALE" and status(pg) == "PENDING" and smtp.messages == []


def test_unknown_action_uuid_claims_nothing(pg):
    setup(pg)
    assert go(pg, "00000000-0000-0000-0000-000000000000")[0] == "ALREADY_DONE_OR_STALE"


def test_x22_a_manual_reply_already_in_the_sent_folder_blocks_the_send(pg):
    sid, lid, uuid = setup(pg)
    imap = FakeImap({"[Gmail]/Sent Mail": [(5, b"From: faiz@gmail.example\nIn-Reply-To: <r1@co1.example>\n\nhi", ())]})
    out, smtp = go(pg, uuid, imap=imap)
    assert out == "ALREADY_REPLIED" and status(pg) == "SKIPPED_ALREADY_REPLIED" and smtp.messages == []


def test_x22_when_the_sent_folder_cannot_be_checked_we_do_not_send(pg):
    sid, lid, uuid = setup(pg)
    out, smtp = go(pg, uuid, imap=FakeImap({}))                   # no Sent folder at all
    assert out == "CHECK_FAILED" and status(pg) == "PENDING" and smtp.messages == []


def test_sd7_kill_switch_off_blocks_and_keeps_the_item_pending(pg):
    sid, lid, uuid = setup(pg)
    pg.execute("UPDATE system_config SET value = 'false' WHERE key = 'GLOBAL_SEND_ENABLED'")
    out, smtp = go(pg, uuid)
    assert out == "SENDING_DISABLED" and status(pg) == "PENDING" and smtp.messages == []


def test_a_suppressed_address_is_never_mailed(pg):
    sid, lid, uuid = setup(pg)
    add_suppression(pg, "agency_self", "EMAIL", "OPT_OUT", email="p1@co1.example")
    out, smtp = go(pg, uuid)
    assert out == "SUPPRESSED" and status(pg) == "SKIPPED_SUPPRESSED" and smtp.messages == []


def test_login_refused_puts_the_item_back_to_pending(pg):
    sid, lid, uuid = setup(pg)
    smtp = FakeSMTPServer(fail_with=("login", smtplib.SMTPAuthenticationError(535, b"bad")))
    out, _ = go(pg, uuid, smtp=smtp)
    assert out == "NOT_SENT" and status(pg) == "PENDING"


def test_unclear_failure_stays_sending_so_it_can_never_be_sent_twice(pg):
    sid, lid, uuid = setup(pg)
    smtp = FakeSMTPServer(fail_with=("send", TimeoutError("timed out after DATA")))
    out, _ = go(pg, uuid, smtp=smtp)
    assert out == "SENT_UNCONFIRMED" and status(pg) == "SENDING"
    assert go(pg, uuid)[0] == "ALREADY_DONE_OR_STALE"
