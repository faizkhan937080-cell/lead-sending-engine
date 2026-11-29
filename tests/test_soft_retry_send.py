from datetime import timedelta

from inbox import bounce_handler
from inbox.dsn_parser import Dsn
from tests import sender_kit
from tests.inbox_kit import NOW


def test_soft_bounced_touch_is_sent_again_by_the_sender_and_keeps_its_strike_count(box):
    pg, sid = box
    (lid,) = sender_kit.leads(pg, 1)
    pg.execute("UPDATE leads SET status = 'APPROVED'")
    first = sender_kit.go(pg, sid)[0]
    assert first["sent"] == 1
    mid = pg.execute("SELECT message_id_header FROM outreach_messages").fetchone()[0]
    bounce_handler.handle(pg, "agency_self", sid, Dsn("SOFT", "4.2.2", mid, ""), sender_kit.NOW)
    assert sender_kit.go(pg, sid)[0].get("sent", 0) == 0                                      # still waiting
    later = sender_kit.NOW + timedelta(hours=4, minutes=1)
    out, smtp = sender_kit.go(pg, sid, now_fn=lambda: later)
    assert out["sent"] == 1 and len(smtp.messages) == 1
    status, strikes = pg.execute("SELECT status, soft_bounce_count FROM outreach_messages").fetchone()
    assert (status, strikes) == ("SENT", 1)
    assert pg.execute("SELECT status, sequence_step FROM leads").fetchone() == ("CONTACTED", 1)
