import smtplib
from datetime import timedelta

import pytest

from engine import selector
from engine.sender import MAX_RUN_SECONDS, run_sender
from smoke_test.fakes import FakeSMTPServer
from tests.helpers import Tracker, add_lead, add_sender
from tests.sender_kit import KEY, NOW, flags, go, leads, rows


def test_r1_graceful_exit_before_twenty_five_minutes(box):
    pg, sid = box
    leads(pg, 20)
    clock = {"t": 0.0}
    out, smtp = go(pg, sid, clock=lambda: clock["t"], sleep=lambda g: clock.__setitem__("t", clock["t"] + g))
    assert out["stopped"] == "budget" and 2 <= out["sent"] < 20
    assert clock["t"] < MAX_RUN_SECONDS == 1500
    assert rows(pg).count("SENT") == out["sent"] and "SENDING_LOCKED" not in rows(pg)


def test_gap_between_sends_is_three_to_eight_minutes(box):
    pg, sid = box
    leads(pg, 4)
    gaps = []
    go(pg, sid, sleep=gaps.append)
    real = [g for g in gaps if g]
    assert len(real) == 3 and all(180 <= g <= 480 for g in real)


def test_no_db_session_is_open_during_smtp_or_sleep(box):
    pg, sid = box
    leads(pg, 2)
    tracker = Tracker(pg)

    class Strict(FakeSMTPServer):
        def send_message(self, msg):
            assert tracker.open == 0
            super().send_message(msg)

    smtp = Strict()
    out = run_sender(tracker, sid, smtp_factory=smtp, sleep=lambda s: tracker.open == 0 or pytest.fail("db open"),
                     now_fn=lambda: NOW, enforce_window=False, key=KEY)
    assert out["sent"] == 2


def test_daily_limit_is_clamped_by_the_immutable_guard(pg):
    flags(pg)
    sid = add_sender(pg, "faiz@gmail.com", key=KEY, daily_limit=500)
    leads(pg, 20)
    out, smtp = go(pg, sid)
    assert out["sent"] == 15 and out["stopped"] == "daily_limit" and len(smtp.messages) == 15


def test_utc_day_rollover_resets_the_counter(box):
    pg, sid = box
    leads(pg, 2)
    go(pg, sid)
    assert pg.execute("SELECT daily_sent_utc, counted_utc_date FROM sender_accounts").fetchone()[0] == 2
    from senders import sender_state
    assert sender_state.sent_today(pg, sid, (NOW + timedelta(days=1)).date()) == 0


def test_followups_thread_to_email_1_from_the_same_mailbox(box):
    pg, sid = box
    leads(pg, 1)
    _, smtp = go(pg, sid)
    first = smtp.messages[0]
    later = NOW + timedelta(days=4)
    out, smtp2 = go(pg, sid, now_fn=lambda: later)
    second = smtp2.messages[0]
    assert out["sent"] == 1 and second["Subject"] == "Re: " + first["Subject"]
    assert second["In-Reply-To"] == first["Message-ID"] and second["References"] == first["Message-ID"]
    third = go(pg, sid, now_fn=lambda: later + timedelta(days=10))[1].messages[0]
    assert third["References"] == f"{first['Message-ID']} {second['Message-ID']}"
    assert go(pg, sid, now_fn=lambda: later + timedelta(days=60))[1].messages == []       # touch 4 needs score 85
    assert pg.execute("SELECT status FROM leads").fetchone()[0] == "EXHAUSTED_COOLDOWN"


def test_fourth_touch_only_for_p1_leads(box):
    pg, sid = box
    leads(pg, 1, score=90)
    when = NOW
    for step in range(4):
        out, smtp = go(pg, sid, now_fn=lambda w=when: w)
        assert out.get("sent") == 1, step
        when += timedelta(days=15)
    assert rows(pg) == ["SENT"] * 4
    assert pg.execute("SELECT status FROM leads").fetchone()[0] == "EXHAUSTED_COOLDOWN"


def test_gates_suppression_company_lock_seg_and_window(box):
    pg, sid = box
    a, b = leads(pg, 2)
    pg.execute("UPDATE leads SET company_domain = 'shared.example'")                 # same company
    pg.execute("INSERT INTO suppression_list (tenant_id, suppression_tier, scope, email_lower, reason) "
               "VALUES (NULL, 'GLOBAL', 'EMAIL', 'p9@co9.example', 'HARD_BOUNCE')")
    add_lead(pg, "p9@co9.example", company_domain="co9.example", country_iso2="US", state_or_city="NY",
             lead_score=99, status="NEW", full_name="Nine Person", company_name="Nine")
    pg.execute("INSERT INTO mx_domain_cache (domain, mx_provider, is_seg) VALUES ('co7.example', 'proofpoint', TRUE)")
    add_lead(pg, "p7@co7.example", company_domain="co7.example", country_iso2="US", state_or_city="NY",
             lead_score=98, status="NEW", full_name="Seven Person", company_name="Seven")
    add_lead(pg, "w@west.example", company_domain="west.example", country_iso2="US", state_or_city="CA",
             lead_score=97, status="NEW", full_name="West Person", company_name="West")
    out, smtp = go(pg, sid, enforce_window=True)
    assert out["suppressed"] == 1 and out["seg_blocked"] == 1 and out["outside_window"] == 1
    assert out["company_locked"] == 1 and out["sent"] == 1


@pytest.mark.parametrize("auto_saves,calls", [(True, 0), (False, 2)])
def test_e5_imap_append_only_when_mailbox_does_not_auto_save(pg, auto_saves, calls):
    flags(pg)
    sid = add_sender(pg, "faiz@corp.example", key=KEY, daily_limit=15, auto_saves_sent=auto_saves, provider="zoho")
    leads(pg, 2)
    saved = []
    go(pg, sid, append_fn=lambda sender, raw: saved.append(raw))
    assert len(saved) == calls and all(b"Message-ID" in r for r in saved)


def test_only_active_senders_send(pg):
    flags(pg)
    sid = add_sender(pg, "faiz@gmail.com", status="WARMUP", key=KEY)
    leads(pg, 1)
    assert go(pg, sid)[0] == {"stopped": "sender_not_active"}
    assert go(pg, 99999)[0] == {"stopped": "sender_not_active"}
