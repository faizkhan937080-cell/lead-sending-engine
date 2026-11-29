import smtplib
from datetime import timedelta

import pytest

from engine import selector
from engine.sender import MAX_RUN_SECONDS
from smoke_test.fakes import FakeSMTPServer
from tests.helpers import Tracker, add_lead, add_sender
from tests.sender_kit import KEY, NOW, flags, go, leads, rows


def test_g4_535_pauses_sender_at_once_with_no_retry_and_urgent_alert(box):
    pg, sid = box
    leads(pg, 3)
    alerts = []
    smtp = FakeSMTPServer(fail_with=("login", smtplib.SMTPAuthenticationError(535, b"bad creds")))
    out, _ = go(pg, sid, smtp, notifier=lambda title, msg, env=None: alerts.append((title, msg)))
    assert out["stopped"] == "auth_paused" and len(smtp.helo_names) == 1       # one attempt, no storm
    assert pg.execute("SELECT status FROM sender_accounts").fetchone()[0] == "AUTH_PAUSED"
    assert rows(pg) == [] and pg.execute("SELECT daily_sent_utc FROM sender_accounts").fetchone()[0] == 0
    assert len(alerts) == 1 and "@" not in alerts[0][1] and "faiz" not in alerts[0][1].lower()
    again, smtp2 = go(pg, sid)
    assert again == {"stopped": "sender_not_active"} and smtp2.helo_names == []


def test_535_on_534_too(box):
    pg, sid = box
    leads(pg, 1)
    smtp = FakeSMTPServer(fail_with=("login", smtplib.SMTPAuthenticationError(534, b"app password needed")))
    out, _ = go(pg, sid, smtp, notifier=lambda *a, **k: None)
    assert out["stopped"] == "auth_paused"


@pytest.mark.parametrize("where", ["login", "send"])
def test_ma3_421_starts_six_hour_cooldown(box, where):
    pg, sid = box
    leads(pg, 3)
    smtp = FakeSMTPServer(fail_with=(where, smtplib.SMTPResponseException(421, b"too many")))
    out, _ = go(pg, sid, smtp)
    assert out["stopped"] == "throttled"
    status, until = pg.execute("SELECT status, throttle_until_utc FROM sender_accounts").fetchone()
    assert status == "THROTTLE_COOLDOWN" and timedelta(hours=5, minutes=59) < until - NOW <= timedelta(hours=6)
    assert rows(pg) == []                                   # released: it never left


def test_454_also_cools_down_and_cooldown_ends(box):
    from senders import sender_state
    pg, sid = box
    leads(pg, 1)
    go(pg, sid, FakeSMTPServer(fail_with=("send", smtplib.SMTPResponseException(454, b"temp"))))
    assert sender_state.release_cooldowns(pg, NOW + timedelta(hours=5)) == 0
    assert sender_state.release_cooldowns(pg, NOW + timedelta(hours=7)) == 1
    assert pg.execute("SELECT status FROM sender_accounts").fetchone()[0] == "ACTIVE"


def test_refused_recipient_marks_bounce_and_continues(box):
    pg, sid = box
    leads(pg, 2)
    smtp = FakeSMTPServer(fail_with=("send", smtplib.SMTPRecipientsRefused({"x": (550, b"no such user")})))
    out, _ = go(pg, sid, smtp)
    assert out["recipient_refused"] == 2 and "stopped" not in out
    assert rows(pg) == ["BOUNCED", "BOUNCED"]
    assert pg.execute("SELECT count(*) FROM leads WHERE status = 'BOUNCED'").fetchone()[0] == 2


def test_ambiguous_failure_keeps_the_lock_and_never_resends(box):
    pg, sid = box
    leads(pg, 1)
    out, _ = go(pg, sid, FakeSMTPServer(fail_with=("send", TimeoutError("timed out after DATA"))))
    assert out["stopped"] == "transient_error" and out["ambiguous"] == 1
    assert rows(pg) == ["SENDING_LOCKED"]
    again, smtp = go(pg, sid)
    assert again.get("already_exists") == 1 and smtp.messages == []


def test_copy_error_is_recorded_then_retried_after_a_fix(box):
    pg, sid = box
    (lead_id,) = leads(pg, 1)
    pg.execute("UPDATE leads SET audit_fact = 'Great site!' WHERE id = %s", (lead_id,))
    out, smtp = go(pg, sid)
    assert out["copy_error"] == 1 and smtp.messages == [] and rows(pg) == ["COPY_ERROR"]
    assert pg.execute("SELECT count(*) FROM company_locks").fetchone()[0] == 0
    pg.execute("UPDATE leads SET audit_fact = '[SpeedMs=2400]' WHERE id = %s", (lead_id,))
    out2, smtp2 = go(pg, sid)
    assert out2["sent"] == 1 and rows(pg) == ["SENT"] and len(smtp2.messages) == 1
