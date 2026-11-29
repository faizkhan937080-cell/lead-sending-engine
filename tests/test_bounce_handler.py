from datetime import timedelta

from inbox import bounce_handler, mime_decode, pipeline
from inbox.dsn_parser import Dsn
from tests.inbox_kit import NOW, ctx, one, sent, world
from tests.mail_kit import dsn


def handle(pg, sid, d, now=NOW):
    return bounce_handler.handle(pg, "agency_self", sid, d, now)


def test_x17_hard_bounce_marks_bounced_and_adds_a_global_email_suppression(pg):
    sid, (lid,) = world(pg)
    out = pipeline.process(pg, ctx(pg, sid), mime_decode.decode(dsn(status="5.1.1", original_id="<o1@gmail.example>")))
    assert out == "BOUNCE_HARD"
    assert one(pg, "SELECT status FROM outreach_messages") == "BOUNCED"
    assert pg.execute("SELECT status, next_send_at_utc IS NULL FROM leads").fetchone() == ("BOUNCED", True)
    tier, tenant, reason, scope = pg.execute(
        "SELECT suppression_tier, tenant_id, reason, scope FROM suppression_list").fetchone()
    assert (tier, tenant, reason, scope) == ("GLOBAL", None, "HARD_BOUNCE", "EMAIL")


def test_bounce_without_original_id_falls_back_to_the_recipient(pg):
    sid, (lid,) = world(pg)
    assert handle(pg, sid, Dsn("HARD", "5.1.1", "", "p1@co1.example")) == "BOUNCE_HARD"


def test_unmatched_or_unknown_dsn_changes_nothing(pg):
    sid, _ = world(pg)
    assert handle(pg, sid, Dsn("HARD", "5.1.1", "<nope@x.example>", "")) == "DSN_UNMATCHED"
    assert handle(pg, sid, Dsn("UNKNOWN", "", "<o1@gmail.example>", "")) == "DSN_UNMATCHED"
    assert handle(pg, sid, Dsn("DELAYED", "4.4.7", "<o1@gmail.example>", "")) == "DSN_DELAYED"
    assert one(pg, "SELECT status FROM outreach_messages") == "SENT"


def soft(pg, sid, now):
    return handle(pg, sid, Dsn("SOFT", "4.2.2", "<o1@gmail.example>", "p1@co1.example"), now)


def test_os2_soft_bounce_three_strike_backoff_4h_24h_72h_then_exhausted(pg):
    sid, (lid,) = world(pg)
    waits = []
    for strike in range(1, 4):
        assert soft(pg, sid, NOW) == "BOUNCE_SOFT"
        retry = one(pg, "SELECT next_retry_at_utc FROM outreach_messages")
        waits.append(retry - NOW)
        assert one(pg, "SELECT status FROM outreach_messages") == "SOFT_BOUNCE_RETRY"
        assert one(pg, "SELECT soft_bounce_count FROM outreach_messages") == strike
    assert waits == [timedelta(hours=4), timedelta(hours=24), timedelta(hours=72)]
    assert soft(pg, sid, NOW) == "BOUNCE_SOFT_EXHAUSTED"
    assert one(pg, "SELECT status FROM outreach_messages") == "SOFT_BOUNCE_EXHAUSTED"
    assert pg.execute("SELECT status, next_send_at_utc IS NULL FROM leads").fetchone() == ("SOFT_BOUNCE_EXHAUSTED", True)
    assert one(pg, "SELECT count(*) FROM suppression_list") == 0          # a soft bounce never suppresses


def test_soft_bounce_requeues_the_same_touch_at_retry_time(pg):
    from engine import selector
    sid, (lid,) = world(pg)                                                 # touch 1 sent, lead at step 1
    soft(pg, sid, NOW)
    assert pg.execute("SELECT status, sequence_step FROM leads").fetchone() == ("APPROVED", 0)
    assert selector.select_candidates(pg, "agency_self", sid, True, NOW) == []                       # not yet
    got = selector.select_candidates(pg, "agency_self", sid, True, NOW + timedelta(hours=4, minutes=1))
    assert [g["id"] for g in got] == [lid]


def test_soft_bounce_on_a_followup_rewinds_one_step_only(pg):
    sid, (lid,) = world(pg, step=2)
    sent(pg, sid, lid, 2, "<o2@gmail.example>", "Re: Quick question")
    out = handle(pg, sid, Dsn("SOFT", "4.2.2", "<o2@gmail.example>", ""), NOW)
    assert out == "BOUNCE_SOFT"
    assert pg.execute("SELECT status, sequence_step FROM leads").fetchone() == ("CONTACTED", 1)


def test_soft_bounce_after_the_lead_replied_does_not_resurrect_the_sequence(pg):
    sid, (lid,) = world(pg)
    pg.execute("UPDATE leads SET status = 'REPLIED'")
    soft(pg, sid, NOW)
    assert one(pg, "SELECT status FROM leads") == "REPLIED"
