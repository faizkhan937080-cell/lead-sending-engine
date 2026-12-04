from engine import warmup
from inbox import pipeline
from tests.inbox_kit import NOW, ctx, inbound, one, world
from tests.mail_kit import FOOTER, quoted_reply


def run(pg, sid, mail):
    c = ctx(pg, sid)
    return pipeline.process(pg, c, mail), c


def test_x16_thread_match_by_in_reply_to_creates_an_approval_item(pg):
    sid, (lid,) = world(pg)
    out, c = run(pg, sid, inbound("someone.else@gmail.example", In_Reply_To="<o1@gmail.example>"))
    assert out == "POSITIVE"
    assert one(pg, "SELECT status FROM leads WHERE id = %s", lid) == "REPLIED"
    assert one(pg, "SELECT next_send_at_utc IS NULL FROM leads WHERE id = %s", lid)
    row = pg.execute("SELECT intent_class, status, sla_due_at_utc, action_uuid, latest_msg_id FROM approval_queue").fetchone()
    assert row[0] == "POSITIVE" and row[1] == "PENDING" and row[2] == NOW.replace(minute=30)
    assert row[3] is not None and c.alerts[0][1] == 5 and len(c.drafts) == 1


def test_x16_thread_match_by_references_header(pg):
    sid, (lid,) = world(pg)
    out, _ = run(pg, sid, inbound("x@other.example", References="<zz@x.example> <o1@gmail.example>"))
    assert out == "POSITIVE"


def test_x16_thread_match_by_exact_from_address(pg):
    sid, _ = world(pg)
    assert run(pg, sid, inbound("p1@co1.example", subject="something unrelated"))[0] == "POSITIVE"


def test_x16_thread_match_by_subject_plus_company_domain(pg):
    sid, _ = world(pg)
    out, _ = run(pg, sid, inbound("colleague@co1.example", subject="RE: Re: Quick question"))
    assert out == "POSITIVE"


def test_subject_alone_without_matching_domain_is_not_a_thread(pg):
    sid, _ = world(pg)
    out, _ = run(pg, sid, inbound("stranger@elsewhere.example", subject="Re: Quick question"))
    assert out == "NOT_A_LEAD" and one(pg, "SELECT count(*) FROM approval_queue") == 0


def test_os1_quoted_footer_does_not_opt_the_lead_out(pg):
    sid, (lid,) = world(pg)
    mail = inbound("p1@co1.example", body=quoted_reply("Yes, let's talk."))
    out, _ = run(pg, sid, mail)
    assert out == "POSITIVE" and one(pg, "SELECT count(*) FROM suppression_list") == 0
    assert FOOTER.split()[0] in mail.full_body


def test_sd16_opt_out_is_tenant_scoped_and_stops_followups(pg):
    sid, (lid,) = world(pg)
    out, c = run(pg, sid, inbound("p1@co1.example", body="Please remove me from your list."))
    assert out == "OPT_OUT" and not c.alerts and one(pg, "SELECT count(*) FROM approval_queue") == 0
    tier, tenant, reason = pg.execute("SELECT suppression_tier, tenant_id, reason FROM suppression_list").fetchone()
    assert (tier, tenant, reason) == ("TENANT_SCOPED", "agency_self", "OPT_OUT")
    assert one(pg, "SELECT status FROM leads WHERE id = %s", lid) == "UNSUBSCRIBED"


def test_question_intent_is_queued_with_a_draft(pg):
    sid, _ = world(pg)
    out, c = run(pg, sid, inbound("p1@co1.example", body="How much does this cost?"))
    assert out == "QUESTION" and "15 minute call" in c.drafts[0][3]


def test_uncertain_reply_still_stops_followups_but_is_a_quieter_alert(pg):
    sid, (lid,) = world(pg)
    out, c = run(pg, sid, inbound("p1@co1.example", body="hmm"))
    assert out == "UNCERTAIN" and c.alerts[0][1] == 3
    assert one(pg, "SELECT status FROM leads WHERE id = %s", lid) == "REPLIED"


def test_x14_step2_warmup_token_and_own_mailbox_are_ignored(pg, monkeypatch):
    sid, _ = world(pg)
    monkeypatch.setenv("WARMUP_HMAC_KEY", "k")
    token = warmup.warmup_token("<w1@gmail.example>")
    mail = inbound("peer@gmail.example", X_Warmup_Token=token, Message_ID="<w1@gmail.example>")
    assert run(pg, sid, mail)[0] == "IGNORED_SELF"
    assert run(pg, sid, inbound("faiz@gmail.example"))[0] == "IGNORED_SELF"
    assert one(pg, "SELECT count(*) FROM approval_queue") == 0


def test_step3_ooo_reschedules_followup_to_return_date_plus_two_days(pg):
    sid, (lid,) = world(pg)
    mail = inbound("p1@co1.example", subject="Out of Office: Re: Quick question", body="I am away, back on 20 March.",
                   Auto_Submitted="auto-replied", In_Reply_To="<o1@gmail.example>")
    out, c = run(pg, sid, mail)
    assert out == "OOO_RESCHEDULED" and not c.alerts
    assert one(pg, "SELECT next_send_at_utc::date FROM leads WHERE id = %s", lid).isoformat() == "2026-03-22"
    assert one(pg, "SELECT status FROM leads WHERE id = %s", lid) == "CONTACTED"
    assert one(pg, "SELECT status FROM approval_queue") == "INFO" and one(pg, "SELECT intent_class FROM approval_queue") == "BOT"


def test_step3_other_auto_replies_are_ignored_not_alerted(pg):
    sid, _ = world(pg)
    out, c = run(pg, sid, inbound("p1@co1.example", Precedence="bulk", In_Reply_To="<o1@gmail.example>"))
    assert out == "AUTO_IGNORED" and not c.alerts and one(pg, "SELECT count(*) FROM approval_queue") == 0


def test_sd21_unmatched_newsletter_is_dropped_silently(pg):
    sid, _ = world(pg)
    out, c = run(pg, sid, inbound("news@brand.example", subject="Big sale", List_Unsubscribe="<mailto:x@y.example>"))
    assert out == "PROMO_DROPPED" and not c.alerts and not c.drafts
    assert one(pg, "SELECT count(*) FROM approval_queue") == 0


def test_sd21_newsletter_naming_a_contacted_company_is_still_not_a_referral(pg):
    sid, _ = world(pg)
    out, _ = run(pg, sid, inbound("noreply@brand.example", subject="News", body="Zeta Corp1 is in the news"))
    assert out == "PROMO_DROPPED"


def test_sd21_matched_reply_with_bulk_header_is_not_dropped(pg):
    sid, _ = world(pg)
    out, _ = run(pg, sid, inbound("p1@co1.example", List_Id="<x.y>", In_Reply_To="<o1@gmail.example>"))
    assert out == "POSITIVE"
