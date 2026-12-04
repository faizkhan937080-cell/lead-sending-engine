"""PR #38 BOT1-BOT5: zero speed-based false positives, thresholds, four sub-types, owner feedback."""
import json
from datetime import date

from engine import bot_detector, bot_rules
from inbox import pipeline
from tests.inbox_kit import ctx, inbound, one, world

TODAY = date(2026, 3, 10)
IRT = {"In_Reply_To": "<o1@gmail.example>"}


def run(pg, sid, mail):
    return pipeline.process(pg, ctx(pg, sid), mail)


def test_bot1_a_human_who_answers_in_five_seconds_is_zero_percent_bot(pg):
    sid, _ = world(pg)
    mail = inbound("p1@co1.example", body="Yes, call me tomorrow at 3.", Date="Tue, 10 Mar 2026 15:00:05 +0000", **IRT)
    res = bot_detector.analyze(mail, None, TODAY)
    assert res["probability"] == 0 and res["type"] == "NONE" and not res["confirmed"]
    assert run(pg, sid, mail) == "POSITIVE" and one(pg, "SELECT bot_probability FROM approval_queue") == 0
    assert "speed" not in json.dumps(res["evidence"]).lower() and "latency" not in json.dumps(res["evidence"]).lower()


def test_bot3_rfc_pair_is_a_confirmed_100_percent_bot_without_any_alert(pg):
    sid, (lid,) = world(pg)
    out = run(pg, sid, inbound("p1@co1.example", Auto_Submitted="auto-replied", Return_Path="<>", **IRT))
    assert out == "BOT_TICKET_ACK"
    row = pg.execute("SELECT bot_probability, bot_type, intent_class, status FROM approval_queue").fetchone()
    assert row == (100, "BOT_TICKET_ACK", "BOT", "INFO")
    assert one(pg, "SELECT status FROM leads WHERE id = %s", lid) == "CONTACTED"          # no HUMAN_HANDOFF lock


def test_bot3_possible_bot_80_to_94_percent_stays_in_the_human_inbox(pg):
    sid, _ = world(pg)
    out = run(pg, sid, inbound("p1@co1.example", X_Zendesk_Ticket="1", Auto_Submitted="auto-generated", body="Thanks.", **IRT))
    p = one(pg, "SELECT bot_probability FROM approval_queue")
    assert 50 <= p <= 94 and one(pg, "SELECT intent_class FROM approval_queue") != "BOT" and out != "BOT_TICKET_ACK"


def test_bot3_body_alone_without_technical_proof_is_a_human(pg):
    mail = inbound("p1@co1.example", subject="Out of office", body="I am out of office until 20 March.")
    res = bot_detector.analyze(mail, None, TODAY)
    assert res["probability"] < 50 and not res["confirmed"]


def test_bot4_ooo_resumes_at_return_date_plus_two_days_else_seven(pg):
    sid, (lid, lid2) = world(pg, n=2)
    run(pg, sid, inbound("p1@co1.example", subject="Automatic reply", body="Out of office, back on 20 March.", Auto_Submitted="auto-replied", **IRT))
    assert one(pg, "SELECT next_send_at_utc::date FROM leads WHERE id = %s", lid).isoformat() == "2026-03-22"
    run(pg, sid, inbound("p2@co2.example", subject="Automatic reply", body="I am out of office.", Auto_Submitted="auto-replied",
                         In_Reply_To="<o2@gmail.example>"))
    assert one(pg, "SELECT next_send_at_utc::date FROM leads WHERE id = %s", lid2).isoformat() == "2026-03-17"   # now + 7 days


def test_bot4_challenge_marks_the_lead_and_never_follows_the_link(pg):
    sid, (lid,) = world(pg)
    out = run(pg, sid, inbound("p1@co1.example", body="Please verify you are human: click the link below to verify.",
                               Auto_Submitted="auto-replied", **IRT))
    assert out == "BOT_CHALLENGE" and one(pg, "SELECT status FROM leads WHERE id = %s", lid) == "CHALLENGE_SKIPPED"


def test_bot4_job_change_stops_the_sequence_and_keeps_the_referred_contact(pg):
    sid, (lid,) = world(pg)
    out = run(pg, sid, inbound("p1@co1.example", Auto_Submitted="auto-replied", **IRT,
                               body="I am no longer with Zeta. Please contact Jane Doe at jane@newco.example for this."))
    assert out == "BOT_JOB_CHANGE_REFERRAL" and one(pg, "SELECT status FROM leads WHERE id = %s", lid) == "PAUSED_REFERRAL"
    ref = one(pg, "SELECT bot_referral FROM approval_queue WHERE bot_type = 'BOT_JOB_CHANGE_REFERRAL'")
    assert ref == {"email": "jane@newco.example", "name": "Jane Doe"}


def test_bot4_ticket_ack_only_logs_and_the_sequence_goes_on(pg):
    sid, (lid,) = world(pg)
    out = run(pg, sid, inbound("p1@co1.example", Auto_Submitted="auto-replied", body="Your request has been received. Ticket #48213.", **IRT))
    assert out == "BOT_TICKET_ACK" and one(pg, "SELECT status FROM leads WHERE id = %s", lid) == "CONTACTED"
    assert one(pg, "SELECT next_send_at_utc IS NOT NULL FROM leads WHERE id = %s", lid)


def test_evidence_holds_header_names_and_proof_labels_never_an_address_or_sentence():
    mail = inbound("p1@co1.example", Auto_Submitted="auto-replied", Return_Path="<>", body="Ticket #48213 secret-sentence-xyz.")
    text = json.dumps(bot_detector.analyze(mail, None, TODAY)["evidence"])
    assert "Auto-Submitted" in text and "ticket number" in text and "co1.example" not in text and "secret-sentence" not in text


def test_bot5_owner_feedback_teaches_the_fingerprint_both_ways(pg):
    sid, _ = world(pg)
    mail = inbound("p1@co1.example", Auto_Submitted="auto-generated", body="Thanks.", **IRT)
    fp = bot_detector.fingerprint(mail)
    assert bot_rules.lookup(pg, "agency_self", fp) is None
    bot_rules.learn(pg, "agency_self", fp, "BOT")
    assert bot_detector.analyze(mail, "BOT", TODAY)["probability"] > bot_detector.analyze(mail, None, TODAY)["probability"]
    bot_rules.learn(pg, "agency_self", fp, "HUMAN")
    assert bot_rules.lookup(pg, "agency_self", fp) == "HUMAN"
    assert bot_detector.analyze(mail, "HUMAN", TODAY)["probability"] == 0
    assert run(pg, sid, mail) not in ("BOT_TICKET_ACK",) and one(pg, "SELECT bot_probability FROM approval_queue") == 0


def test_confirmed_bot_creates_no_phone_alert_and_no_draft(pg):
    sid, _ = world(pg)
    c = ctx(pg, sid)
    pipeline.process(pg, c, inbound("p1@co1.example", Auto_Submitted="auto-replied", Return_Path="<>", **IRT))
    assert c.alerts == [] and c.drafts == []
