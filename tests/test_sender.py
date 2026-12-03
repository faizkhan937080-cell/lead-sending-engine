from datetime import timedelta

import pytest

from engine import selector
from smoke_test.fakes import FakeSMTPServer
from tests.helpers import Tracker, add_lead, add_sender
from tests.sender_kit import KEY, NOW, flags, go, leads, rows


def test_sends_plain_text_and_records_everything(box):
    pg, sid = box
    ids = leads(pg, 2)
    out, smtp = go(pg, sid)
    assert out["sent"] == 2 and len(smtp.messages) == 2
    assert all(m.get_content_type() == "text/plain" for m in smtp.messages)
    assert rows(pg) == ["SENT", "SENT"]
    row = pg.execute("SELECT message_id_header, counted_utc_date, sent_at_utc FROM outreach_messages").fetchone()
    assert row[0].endswith("@gmail.com>") and str(row[1]) == "2026-03-10" and row[2] is not None
    assert pg.execute("SELECT daily_sent_utc FROM sender_accounts").fetchone()[0] == 2
    lead = pg.execute("SELECT status, sequence_step, sticky_sender_id, next_send_at_utc FROM leads WHERE id = %s", (ids[0],)).fetchone()
    assert lead[0] == "CONTACTED" and lead[1] == 1 and lead[2] == sid and lead[3] > NOW + timedelta(days=2)


def test_dry_run_sends_and_writes_nothing(pg):
    flags(pg, dry="true")
    sid = add_sender(pg, "faiz@gmail.com", key=KEY, daily_limit=15)
    leads(pg, 3, status="NEW")
    out, smtp = go(pg, sid)
    assert out == {"would_send": 3} and smtp.messages == []
    assert rows(pg) == [] and pg.execute("SELECT count(*) FROM company_locks").fetchone()[0] == 0
    assert pg.execute("SELECT count(*) FROM leads WHERE status = 'NEW'").fetchone()[0] == 3


def test_approval_mode_only_sends_approved_leads(pg):
    flags(pg, approval="true")
    sid = add_sender(pg, "faiz@gmail.com", key=KEY, daily_limit=15)
    ids = leads(pg, 3, status="NEW")
    assert go(pg, sid)[0] == {}
    assert selector.approve_leads(pg, "agency_self", ids[:2]) == 2
    out, smtp = go(pg, sid)
    assert out["sent"] == 2 and len(smtp.messages) == 2


def test_priority_p1_leads_go_first(box):
    pg, sid = box
    for i, score in enumerate((50, 90, 70, 85), 1):
        add_lead(pg, f"p{i}@co{i}.example", full_name=f"Person Number{i}", company_name=f"Co{i}",
                 company_domain=f"co{i}.example", country_iso2="US", state_or_city="NY", lead_score=score,
                 status="APPROVED", audit_fact="[SpeedMs=2400]")
    _, smtp = go(pg, sid)
    assert [m["To"] for m in smtp.messages] == ["p2@co2.example", "p4@co4.example", "p3@co3.example", "p1@co1.example"]


def test_pre_send_hook_can_skip(box):
    pg, sid = box
    leads(pg, 3)
    out, smtp = go(pg, sid, pre_send_hook=lambda lead, draft: lead["email_lower"] != "p2@co2.example")
    assert out["sent"] == 2 and out["hook_skipped"] == 1
    assert "p2@co2.example" not in [m["To"] for m in smtp.messages]


def test_sd7_kill_switch_mid_batch_stops_before_the_next_smtp(box):
    pg, sid = box
    leads(pg, 5)
    smtp = FakeSMTPServer(after_send=lambda n: pg.execute(
        "UPDATE system_config SET value = 'false' WHERE key = 'GLOBAL_SEND_ENABLED'") if n == 2 else None)
    out, _ = go(pg, sid, smtp)
    assert out["sent"] == 2 and out["stopped"] == "kill_switch" and len(smtp.messages) == 2
    assert rows(pg) == ["SENT", "SENT"]                 # no write-ahead row for the blocked lead


def test_kill_switch_off_from_the_start_sends_nothing(pg):
    flags(pg, send="false")
    sid = add_sender(pg, "faiz@gmail.com", key=KEY, daily_limit=15)
    leads(pg, 2)
    out, smtp = go(pg, sid)
    assert out["stopped"] == "kill_switch" and smtp.messages == [] and rows(pg) == []


def test_kill_switch_is_checked_before_every_send(box, monkeypatch):
    pg, sid = box
    leads(pg, 3)
    from engine import double_lock as module
    checks = []
    real = module.is_global_send_enabled
    monkeypatch.setattr(module, "is_global_send_enabled", lambda c: (checks.append(1), real(c))[1])
    smtp = FakeSMTPServer()
    go(pg, sid, smtp)
    assert len(checks) == len(smtp.messages) == 3
