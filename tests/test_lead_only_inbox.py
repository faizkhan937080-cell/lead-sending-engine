"""PR #29: /inbox gets lead replies only. Promotional, automated and unknown mail is dropped and never saved."""
import pytest

from inbox import pipeline
from tests.inbox_kit import ctx, inbound, one, world

SENDERS = ["noreply@brand.example", "no-reply@brand.example", "donotreply@brand.example", "newsletter@brand.example",
           "marketing@brand.example", "promo@brand.example", "notifications@brand.example", "updates@brand.example",
           "mailer-daemon@brand.example", "no-reply@accounts.google.com", "alerts@google.com"]
HEADERS = [{"List_Unsubscribe": "<mailto:u@x.example>"}, {"Precedence": "bulk"}, {"Precedence": "junk"},
           {"Precedence": "list"}, {"X_Auto_Response_Suppress": "All"}]


def run(pg, sid, mail):
    return pipeline.process(pg, ctx(pg, sid), mail)


@pytest.mark.parametrize("addr", SENDERS)
def test_automated_and_company_addresses_never_reach_the_inbox(pg, addr):
    sid, _ = world(pg)
    assert run(pg, sid, inbound(addr, subject="Re: Quick question", In_Reply_To="<o1@gmail.example>")) in (
        "PROMO_DROPPED", "AUTO_IGNORED", "DSN_UNMATCHED")
    assert one(pg, "SELECT count(*) FROM approval_queue") == 0


@pytest.mark.parametrize("headers", HEADERS)
def test_bulk_headers_drop_even_mail_from_a_lead_address(pg, headers):
    sid, _ = world(pg)
    assert run(pg, sid, inbound("p1@co1.example", **headers)) in ("PROMO_DROPPED", "AUTO_IGNORED")
    assert one(pg, "SELECT count(*) FROM approval_queue") == 0


def test_pr38_auto_submitted_alone_is_only_a_possible_bot_so_a_human_still_sees_it(pg):
    sid, _ = world(pg)
    out = run(pg, sid, inbound("p1@co1.example", Auto_Submitted="auto-generated", In_Reply_To="<o1@gmail.example>"))
    assert out not in ("PROMO_DROPPED", "AUTO_IGNORED")
    assert one(pg, "SELECT bot_probability FROM approval_queue") == 60 and one(pg, "SELECT intent_class FROM approval_queue") != "BOT"


def test_non_lead_senders_are_not_saved_even_if_human(pg):
    sid, _ = world(pg)
    assert run(pg, sid, inbound("someone@random.example", subject="Offer for you")) == "NOT_A_LEAD"
    assert one(pg, "SELECT count(*) FROM approval_queue") == 0


def test_real_replies_still_arrive_by_message_id_and_by_lead_address(pg):
    sid, _ = world(pg)
    assert run(pg, sid, inbound("someone.else@gmail.example", In_Reply_To="<o1@gmail.example>")) == "POSITIVE"
    assert run(pg, sid, inbound("p1@co1.example", subject="hello")) == "POSITIVE"
    assert one(pg, "SELECT count(*) FROM approval_queue") == 2


def test_cleanup_migration_removes_junk_keeps_real_replies_and_is_repeatable(pg):
    from pathlib import Path
    sid, (lid,) = world(pg)
    rows = [(lid, "p1@co1.example"), (None, "stranger@x.example"), (lid, "newsletter@brand.example"), (lid, "no-reply@accounts.google.com")]
    for lead, addr in rows:
        pg.execute("INSERT INTO approval_queue (lead_id, sender_id, from_email, intent_class, status) VALUES "
                   "(%s, %s, %s, 'POSITIVE', 'PENDING')", (lead, sid, addr))
    sql = Path("db/migrations/015_clean_inbox_junk.sql").read_text()
    pg.execute(sql)
    assert pg.execute("SELECT from_email FROM approval_queue").fetchall() == [("p1@co1.example",)]
    assert one(pg, "SELECT n FROM ops_events WHERE kind = 'inbox_cleaned'") == 3
    pg.execute(sql)
    assert one(pg, "SELECT count(*) FROM ops_events WHERE kind = 'inbox_cleaned'") == 1
