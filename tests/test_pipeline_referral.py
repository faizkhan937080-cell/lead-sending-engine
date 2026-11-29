import pytest

from inbox import pipeline
from tests.inbox_kit import NOW, ctx, inbound, one, world
from tests.mail_kit import quoted_reply


def run(pg, sid, mail):
    c = ctx(pg, sid)
    return pipeline.process(pg, c, mail), c


@pytest.mark.parametrize("body,how", [
    ("Hi, please speak to Person at Zeta Corp1, they handle this.", "company"),
    ("Forwarding: contact p1@co1.example directly.", "email"),
    ("Visit www.co1.example for details, then reply.", "domain"),
    ("Ref <o1@gmail.example> ... this was sent to me", "message_id")])
def test_sd21_ma6_cross_domain_referral_uses_full_body(pg, body, how):
    sid, (lid,) = world(pg)
    pg.execute("UPDATE outreach_messages SET message_id_header = '<a1b2c3d4e5f60718293a4b5c6d7e8f90@gmail.example>'")
    body = body.replace("<o1@gmail.example>", "<a1b2c3d4e5f60718293a4b5c6d7e8f90@gmail.example>")
    out, c = run(pg, sid, inbound("boss@unrelated.example", subject="Fwd: intro", body=body))
    assert out == "REFERRAL_HOT"
    assert c.alerts[0][1] == 5 and len(c.drafts) == 1
    assert one(pg, "SELECT status FROM leads WHERE id = %s", lid) == "PAUSED_REFERRAL"
    assert pg.execute("SELECT intent_class, status FROM approval_queue").fetchone() == ("REFERRAL_HOT", "PENDING")


def test_ma6_referral_found_only_in_quoted_text_still_matches(pg):
    sid, _ = world(pg)
    body = quoted_reply("Can you take this one?", "Hello from Zeta Corp1 about your request.")
    assert run(pg, sid, inbound("boss@unrelated.example", subject="hi", body=body))[0] == "REFERRAL_HOT"


def test_referral_older_than_45_days_does_not_match(pg):
    sid, (lid,) = world(pg)
    pg.execute("UPDATE outreach_messages SET sent_at_utc = %s", (NOW.replace(month=1, day=1),))
    assert run(pg, sid, inbound("boss@unrelated.example", subject="hi", body="about Zeta Corp1"))[0] == "UNTRACKED"


def test_clean_unmatched_human_goes_to_untracked_silently(pg):
    sid, _ = world(pg)
    out, c = run(pg, sid, inbound("stranger@nowhere.example", subject="Hello", body="Hi, a question about pricing"))
    assert out == "UNTRACKED" and not c.alerts and not c.drafts
    assert pg.execute("SELECT intent_class, status FROM approval_queue").fetchone() == ("UNTRACKED", "UNTRACKED")


def test_short_or_stoplisted_company_names_never_referral_match(pg):
    sid, _ = world(pg)
    pg.execute("UPDATE leads SET company_name = 'Group'")
    assert run(pg, sid, inbound("a@b.example", subject="x", body="a group of friends"))[0] == "UNTRACKED"


def test_step1_dsn_goes_first_even_from_a_known_domain(pg):
    from tests.mail_kit import dsn
    from inbox import mime_decode
    sid, (lid,) = world(pg)
    out, c = run(pg, sid, mime_decode.decode(dsn(original_id="<o1@gmail.example>")))
    assert out == "BOUNCE_HARD" and not c.alerts

