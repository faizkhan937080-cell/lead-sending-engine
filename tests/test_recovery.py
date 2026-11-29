import random
from datetime import timedelta

from engine import recovery
from tests import sender_kit
from tests.helpers import Tracker, add_lead, add_sender
from tests.imap_fake import FakeImap
from tests.inbox_kit import NOW, one

KEY = sender_kit.KEY


def locked(pg, auto=True, age_min=60, counted=None, mid="<lock1@gmail.example>"):
    sid = add_sender(pg, "faiz@gmail.example", key=KEY, daily_limit=15, auto_saves_sent=auto,
                     counted_utc_date=counted or NOW.date(), daily_sent_utc=1)
    lid = add_lead(pg, "p1@co1.example", status="APPROVED", sticky_sender_id=sid, lead_score=70)
    at = NOW - timedelta(minutes=age_min)
    pg.execute("INSERT INTO outreach_messages (lead_id, sender_id, touch_number, subject, message_id_header, status, "
               "counted_utc_date, locked_at_utc) VALUES (%s, %s, 1, 'Hi', %s, 'SENDING_LOCKED', %s, %s)",
               (lid, sid, mid, (counted or NOW.date()), at))
    return sid, lid


def fix(pg, sent_folder, **kw):
    imap = FakeImap({"[Gmail]/Sent Mail": sent_folder})
    return recovery.reconcile(Tracker(pg), "agency_self", NOW, imap_factory=imap, key=KEY, rng=random.Random(1), **kw)


def found(mid="<lock1@gmail.example>"):
    return [(3, f"Message-ID: {mid}\nFrom: faiz@gmail.example\n\nbody".encode(), ())]


def test_x15_message_found_in_sent_folder_is_marked_sent_and_the_lead_advances(pg):
    sid, lid = locked(pg)
    assert fix(pg, found()) == {"recovered_sent": 1}
    assert one(pg, "SELECT status FROM outreach_messages") == "SENT"
    status, step, due = pg.execute("SELECT status, sequence_step, next_send_at_utc FROM leads").fetchone()
    assert (status, step) == ("CONTACTED", 1) and due > NOW


def test_x15_absent_from_sent_is_released_without_double_counting(pg):
    sid, lid = locked(pg)
    assert fix(pg, []) == {"released": 1}
    assert one(pg, "SELECT count(*) FROM outreach_messages") == 0
    assert one(pg, "SELECT daily_sent_utc FROM sender_accounts") == 0               # the counted send is given back
    assert one(pg, "SELECT status FROM leads") == "APPROVED"                        # eligible again


def test_ma3_a_lock_from_a_previous_utc_day_does_not_touch_todays_counter(pg):
    yesterday = NOW.date() - timedelta(days=1)
    sid, lid = locked(pg)
    pg.execute("UPDATE outreach_messages SET counted_utc_date = %s", (yesterday,))
    fix(pg, [])
    assert one(pg, "SELECT daily_sent_utc FROM sender_accounts") == 1


def test_locks_younger_than_45_minutes_are_left_alone(pg):
    locked(pg, age_min=44)
    assert fix(pg, []) == {} and one(pg, "SELECT status FROM outreach_messages") == "SENDING_LOCKED"


def test_a_mailbox_that_does_not_save_sent_cannot_prove_absence_so_the_lock_stays(pg):
    locked(pg, auto=False)
    assert fix(pg, []) == {"still_locked": 1}
    assert one(pg, "SELECT status FROM outreach_messages") == "SENDING_LOCKED"


def test_a_mailbox_that_does_not_save_sent_still_confirms_when_the_mail_is_found(pg):
    locked(pg, auto=False)
    assert fix(pg, found()) == {"recovered_sent": 1}


def test_an_unreachable_imap_changes_nothing(pg):
    locked(pg)
    def broken(host, port, timeout=None):
        raise OSError("down")
    out = recovery.reconcile(Tracker(pg), "agency_self", NOW, imap_factory=broken, key=KEY)
    assert out == {"still_locked": 1} and one(pg, "SELECT status FROM outreach_messages") == "SENDING_LOCKED"
