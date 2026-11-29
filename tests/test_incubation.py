import uuid

from engine import incubation
from tests.helpers import add_sender


def traffic(pg, sid, sent, bounced=0, replies=0):
    from tests.helpers import add_lead
    for i in range(sent):
        lead = add_lead(pg, f"t{uuid.uuid4().hex[:10]}@x.example")
        status = "BOUNCED" if i < bounced else "SENT"
        pg.execute("INSERT INTO outreach_messages (lead_id, sender_id, status, sent_at_utc) VALUES (%s, %s, %s, now())",
                   (lead, sid, status))
    for _ in range(replies):
        pg.execute("INSERT INTO approval_queue (sender_id, intent_class) VALUES (%s, 'POSITIVE')", (sid,))


def status(pg, sid):
    return pg.execute("SELECT status FROM sender_accounts WHERE id = %s", (sid,)).fetchone()[0]


def test_m5_bounce_rate_at_two_percent_incubates(pg):
    bad, ok = add_sender(pg, "bad@gmail.com"), add_sender(pg, "ok@gmail.com")
    traffic(pg, bad, 50, bounced=1)           # exactly 2.0%, but only one bounce: not enough evidence
    traffic(pg, ok, 50, bounced=0)
    assert incubation.run_incubation(pg) == {} and status(pg, bad) == "ACTIVE"
    traffic(pg, bad, 50, bounced=2)           # now 3 of 100
    out = incubation.run_incubation(pg)
    assert out == {"US": {bad: "bounce_rate"}} and status(pg, bad) == "INCUBATION" and status(pg, ok) == "ACTIVE"
    assert pg.execute("SELECT action FROM admin_audit_log").fetchone()[0] == "AUTO_INCUBATION"


def test_m5_reply_rate_forty_percent_worse_than_pool_incubates(pg):
    weak, a, b = (add_sender(pg, f"{n}@gmail.com") for n in ("weak", "a", "b"))
    traffic(pg, a, 40, replies=8)             # 20%
    traffic(pg, b, 40, replies=8)             # 20%
    traffic(pg, weak, 40, replies=4)          # 10% = 50% worse
    assert incubation.run_incubation(pg) == {"US": {weak: "reply_rate"}}


def test_m5_thirty_nine_percent_worse_is_tolerated(pg):
    fine, a = add_sender(pg, "fine@gmail.com"), add_sender(pg, "a@gmail.com")
    traffic(pg, a, 100, replies=20)
    traffic(pg, fine, 100, replies=13)        # 35% worse
    assert incubation.run_incubation(pg) == {}


def test_m5_is_country_scoped(pg):
    us_bad = add_sender(pg, "usbad@gmail.com", geo_pool="US")
    us_ok = add_sender(pg, "usok@gmail.com", geo_pool="US")
    in_a, in_b = add_sender(pg, "ina@gmail.com", geo_pool="IN"), add_sender(pg, "inb@gmail.com", geo_pool="IN")
    traffic(pg, us_bad, 60, bounced=6)
    traffic(pg, us_ok, 60, replies=12)
    traffic(pg, in_a, 60, replies=3)          # weak vs the US pool, but the pools never mix
    traffic(pg, in_b, 60, replies=3)
    out = incubation.run_incubation(pg)
    assert list(out) == ["US"] and status(pg, in_a) == status(pg, in_b) == "ACTIVE" and status(pg, us_ok) == "ACTIVE"


def test_m5_small_samples_never_trigger_reply_rule(pg):
    a, b = add_sender(pg, "a@gmail.com"), add_sender(pg, "b@gmail.com")
    traffic(pg, a, 10, replies=5)
    traffic(pg, b, 10, replies=0)
    assert incubation.run_incubation(pg) == {}
