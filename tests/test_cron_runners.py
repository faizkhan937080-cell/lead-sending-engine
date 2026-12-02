"""PR #16: the sender and daily-maintenance runners behind sender.yml and sticky_hold.yml."""
from ops import daily_maintenance, sender_run
from smoke_test.fakes import FakeSMTPServer
from tests.helpers import Tracker, add_sender
from tests.inbox_kit import NOW as INBOX_NOW
from tests.sender_kit import KEY, NOW, flags, leads, rows
from tests.test_sticky_hold import lead_on


def run_all(pg, smtp=None, **kw):
    smtp = smtp or FakeSMTPServer()
    kw = {"sleep": lambda s: None, "now_fn": lambda: NOW, "enforce_window": False, "smtp_factory": smtp, **kw}
    return sender_run.run(Tracker(pg), key=KEY, **kw), smtp


def test_shared_clock_reports_zero_first_then_the_shared_elapsed_time():
    now = iter([110.0, 150.0, 400.0])
    clock = sender_run.shared_clock(100.0, mono=lambda: next(now))
    assert [clock(), clock(), clock()] == [0.0, 10.0, 50.0]


def test_every_active_mailbox_runs_once_and_inactive_ones_never(pg):
    add_sender(pg, "a@gmail.example", daily_limit=15)
    add_sender(pg, "b@gmail.example", daily_limit=15)
    add_sender(pg, "c@gmail.example", status="INCUBATION", daily_limit=15)
    seen = []

    def fake(connect_fn, sender_id, tenant_id, **kw):
        seen.append(sender_id)
        return {"sent": 2, "stopped": "budget"}
    out = sender_run.run(Tracker(pg), run_one=fake)
    assert len(seen) == 2 and out == {"mailboxes": 2, "sent": 4}


def test_one_budget_is_shared_so_the_next_mailbox_waits_for_the_next_run(pg):
    add_sender(pg, "a@gmail.example", daily_limit=15)
    add_sender(pg, "b@gmail.example", daily_limit=15)
    ticks = iter([0.0, 10.0, 1600.0, 1600.0])
    out = sender_run.run(Tracker(pg), mono=lambda: next(ticks), run_one=lambda *a, **k: {"sent": 1})
    assert out == {"mailboxes": 1, "sent": 1, "stopped_budget": 1}


def test_dry_run_would_send_and_writes_nothing(pg):
    flags(pg, dry="true")
    add_sender(pg, "faiz@gmail.com", key=KEY, daily_limit=15)
    leads(pg, 3)
    out, smtp = run_all(pg)
    assert out == {"mailboxes": 1, "would_send": 3} and smtp.messages == [] and rows(pg) == []


def test_global_send_off_means_nothing_is_sent_even_with_dry_run_off(pg):
    flags(pg, dry="false", send="false")
    add_sender(pg, "faiz@gmail.com", key=KEY, daily_limit=15)
    leads(pg, 2)
    out, smtp = run_all(pg)
    assert smtp.messages == [] and rows(pg) == [] and out["mailboxes"] == 1


def test_main_returns_one_when_the_database_is_down():
    def down():
        raise RuntimeError("db down")
    assert sender_run.main({}, connect_fn=down) == 1
    assert daily_maintenance.main({}, connect_fn=down) == 1


def test_daily_maintenance_holds_followups_and_skips_reverify_without_a_key(pg):
    lead_on(pg, "AUTH_PAUSED")
    out = daily_maintenance.run(Tracker(pg), env={}, now=INBOX_NOW)
    assert out["sticky"]["held"] == 1 and out["reverify"] == "skipped_no_key"
    assert pg.execute("SELECT status FROM leads").fetchone()[0] == "PAUSED_SENDER_HOLD"


def test_daily_maintenance_runs_reverify_when_a_key_is_set(pg):
    out = daily_maintenance.run(Tracker(pg), env={"REVERIFY_API_KEY": "k"}, now=INBOX_NOW, verifier=lambda e, k: "valid")
    assert out["sticky"]["held"] == 0 and set(out["reverify"]) >= {"flagged", "expired", "released", "valid"}
