from datetime import date, datetime, timezone

import pytest

from inbox import filters, ooo
from inbox.dsn_parser import parse_dsn
from inbox.mime_decode import decode
from tests.mail_kit import dsn, raw
from email import message_from_bytes, policy

NOW = datetime(2026, 3, 10, 15, 0, tzinfo=timezone.utc)      # Tuesday


def parsed(**kw):
    return parse_dsn(message_from_bytes(dsn(**kw), policy=policy.default))


def test_x17_hard_5xx_is_permanent_and_finds_the_original():
    d = parsed(status="5.1.1", original_id="<abc123@gmail.example>")
    assert d.kind == "HARD" and d.status == "5.1.1"
    assert d.original_message_id == "<abc123@gmail.example>" and d.recipient == "p1@co1.example"


@pytest.mark.parametrize("status", ["4.2.2", "4.4.1", "4.0.0"])
def test_os2_4xx_is_a_soft_bounce(status):
    assert parsed(status=status).kind == "SOFT"


def test_delayed_notice_is_only_a_warning():
    assert parsed(status="4.4.7", action="delayed").kind == "DELAYED"


def test_dsn_is_detected_on_decode_and_normal_mail_is_not():
    assert decode(dsn()).dsn.kind == "HARD"
    assert decode(raw("jane@co1.example", "f@x.example", "Hi", "hello")).dsn is None


def test_postmaster_sender_is_treated_as_dsn_even_without_report_type():
    inbound = decode(raw("postmaster@co1.example", "f@x.example", "Undeliverable: Hi", "550 5.1.1 user unknown"))
    assert inbound.dsn.kind == "HARD"


def own(*a):
    return lambda mid, tok: tok == "good"


def test_x14_warmup_token_and_own_mailboxes_are_self():
    mail = decode(raw("peer@gmail.example", "f@x.example", "hi", "ok", X_Warmup_Token="good", Message_ID="<w@x.example>"))
    assert filters.is_self(mail, frozenset(), own())
    bad = decode(raw("peer@co.example", "f@x.example", "hi", "ok", X_Warmup_Token="forged"))
    assert not filters.is_self(bad, frozenset(), own())
    assert filters.is_self(decode(raw("me@gmail.example", "f@x.example", "hi", "ok")), frozenset({"me@gmail.example"}), own())


@pytest.mark.parametrize("hdr", [{"Auto_Submitted": "auto-replied"}, {"X_Auto_Response_Suppress": "All"},
                                 {"Precedence": "bulk"}, {"Precedence": "auto_reply"}, {"Return_Path": "<>"}])
def test_x13_auto_responder_headers(hdr):
    assert filters.is_auto(decode(raw("a@co.example", "f@x.example", "hi", "ok", **hdr)))


def test_x13_human_mail_and_auto_submitted_no_are_not_auto():
    assert not filters.is_auto(decode(raw("a@co.example", "f@x.example", "hi", "ok", Auto_Submitted="no")))


def test_x13_ticket_bots_are_auto():
    assert filters.is_auto(decode(raw("support@acme.zendesk.example", "f@x.example", "Ticket received", "ok")))


def test_ooo_detected_by_subject():
    assert filters.is_ooo(decode(raw("a@co.example", "f@x.example", "Out of Office: Hi", "back soon")))


@pytest.mark.parametrize("text,expected", [
    ("I am out until 2026-03-20", date(2026, 3, 20)), ("Back on 20 March", date(2026, 3, 20)),
    ("returning March 20th, 2026", date(2026, 3, 20)), ("will return on 5th of April", date(2026, 4, 5)),
    ("no date here", None), ("back on 1 September", date(2026, 9, 1)), ("32 March", None)])
def test_c6_return_date_parsing(text, expected):
    assert ooo.return_date(text, NOW.date()) == expected


def test_c6_resume_is_return_date_plus_one_business_day():
    assert ooo.resume_at("back on 20 March", NOW).date() == date(2026, 3, 23)       # Fri -> Mon
    assert ooo.resume_at("back on 18 March", NOW).date() == date(2026, 3, 19)       # Wed -> Thu


def test_c6_no_date_falls_back_to_seven_days():
    assert ooo.resume_at("I am away", NOW) == datetime(2026, 3, 17, 15, 0, tzinfo=timezone.utc)


def promo(**kw):
    return decode(raw(kw.pop("frm", "news@brand.example"), "f@x.example", "Sale", kw.pop("body", "hi"), **kw),
                  kw.pop("labels", ()))


@pytest.mark.parametrize("hdr", ["List_Unsubscribe", "List_Id", "Feedback_ID", "X_Campaign_ID", "X_SG_EID", "X_MC_User"])
def test_sd21_bulk_headers_make_promo(hdr):
    assert filters.is_promo(promo(**{hdr: "x"}))


@pytest.mark.parametrize("frm", ["noreply@a.example", "newsletter@a.example", "notifications@a.example",
                                 "updates@a.example", "marketing@a.example", "billing@a.example"])
def test_sd21_system_prefixes_make_promo(frm):
    assert filters.is_promo(promo(frm=frm))


def test_sd21_gmail_promotions_category_and_bulk_footer_phrases():
    mail = decode(raw("a@b.example", "f@x.example", "x", "hi"), ("CATEGORY_PROMOTIONS",))
    assert filters.is_promo(mail)
    assert filters.is_promo(promo(frm="a@b.example", body="Great deal.\nManage preferences here"))
    assert not filters.is_promo(promo(frm="jane@co1.example", body="Yes, let's talk."))


def test_c6_a_december_note_pointing_at_january_means_next_year():
    assert ooo.return_date("back 5 January", date(2026, 12, 20)) == date(2027, 1, 5)
