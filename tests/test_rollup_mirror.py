from datetime import timedelta

import pytest

from analytics import traffic
from ops import event_bus, rollup_and_mirror as rm, sheet_mirror
from tests.helpers import add_lead, add_sender
from tests.inbox_kit import NOW, one, sent, world


class FakeSpreadsheet:
    def __init__(self, titles=()):
        self.titles, self.added, self.batches = list(titles), [], []

    def worksheets(self):
        return [type("W", (), {"title": t}) for t in self.titles]

    def add_worksheet(self, title, rows, cols):
        self.added.append(title)
        self.titles.append(title)

    def values_batch_update(self, body):
        self.batches.append(body)


def busy(pg):
    sid, (lid,) = world(pg)
    for k in range(4):
        other = add_lead(pg, f"x{k}@co{k + 9}.example", industry_tag="SaaS", country_iso2=["US", "IN", "UK", "US"][k])
        sent(pg, sid, other, 1, f"<x{k}@gmail.example>", "Hi", at=NOW - timedelta(minutes=50 - 10 * k),
             copy_angle_id="speed")
    pg.execute("UPDATE outreach_messages SET counted_utc_date = %s", (NOW.date(),))
    return sid


def test_sd18_rolling_sixty_minutes_gap_and_eta(pg):
    busy(pg)
    pg.execute("UPDATE leads SET status = 'APPROVED', sequence_step = 0, next_send_at_utc = NULL WHERE email_lower LIKE 'p%'")
    add_lead(pg, "due1@co.example", status="APPROVED")
    add_lead(pg, "due2@co.example", status="APPROVED")
    m = traffic.metrics(pg, NOW, approval_mode=True)
    assert m["emails_sent_last_60m"] == 4 and m["avg_gap_seconds"] == 600.0
    assert m["leads_still_due"] == 3
    assert m["eta_completion_ist"] == "2026-03-10 21:15 IST"          # 15:00 UTC = 20:30 IST, plus 3 leads / 4 per hour = 45 min


def test_sd18_no_recent_sends_means_no_eta(pg):
    world(pg)
    assert traffic.metrics(pg, NOW + timedelta(days=3), True)["eta_completion_ist"] is None


def test_sd17_country_split_is_always_us_in_uk_and_industry_breakdown(pg):
    busy(pg)
    m = traffic.metrics(pg, NOW, True)
    assert m["country_split"] == {"US": 3, "IN": 1, "UK": 1} and m["industry_breakdown"]["SaaS"] == 4


def test_sd17_rollup_is_one_atomic_upsert_per_day(pg, pg_factory):
    busy(pg)
    rm.refresh_rollup(pg_factory, "agency_self", NOW)
    rm.refresh_rollup(pg_factory, "agency_self", NOW + timedelta(minutes=5))
    assert one(pg, "SELECT count(*) FROM dashboard_daily_rollups") == 1
    data = one(pg, "SELECT metrics_json FROM dashboard_daily_rollups")
    assert {"emails_sent_last_60m", "avg_gap_seconds", "eta_completion_ist", "country_split", "industry_breakdown",
            "mailboxes", "copy_brain", "replies", "problems", "sending_enabled"} <= set(data)


def test_sd20_four_zero_pii_tabs_in_one_batch_call(pg, pg_factory):
    busy(pg)
    book = FakeSpreadsheet()
    out = rm.run(pg_factory, book, now_fn=lambda: NOW)
    assert out["sheet_calls"] == 1 and len(book.batches) == 1
    assert book.added == list(sheet_mirror.TABS)
    ranges = [d["range"] for d in book.batches[0]["data"]]
    assert [r.split("!")[0] for r in ranges] == list(sheet_mirror.TABS) and book.batches[0]["valueInputOption"] == "RAW"
    flat = " ".join(str(c) for d in book.batches[0]["data"] for row in d["values"] for c in row)
    assert "@" not in flat and "faiz" not in flat and "Person" not in flat and "sender_" in flat


def test_sd20_tabs_are_padded_so_old_rows_are_wiped_and_existing_tabs_are_reused(pg, pg_factory):
    busy(pg)
    book = FakeSpreadsheet(sheet_mirror.TABS)
    rm.run(pg_factory, book, now_fn=lambda: NOW)
    assert book.added == []
    for d in book.batches[0]["data"]:
        assert len(d["values"]) == sheet_mirror.ROWS and all(len(r) == sheet_mirror.COLS for r in d["values"])


def test_sd20_an_email_like_cell_is_refused_before_anything_is_written():
    book = FakeSpreadsheet(sheet_mirror.TABS)
    with pytest.raises(sheet_mirror.PiiError):
        sheet_mirror.export(book, {"Overview_KPIs": [["Lead", "jane@acme.io"]]})
    assert book.batches == []


def test_problems_log_lists_what_needs_a_human_and_says_all_clear_otherwise(pg, pg_factory):
    busy(pg)
    assert sheet_mirror.problem_rows([])[1][0] == "ALL_CLEAR"
    pg.execute("UPDATE sender_accounts SET status = 'AUTH_PAUSED'")
    pg.execute("INSERT INTO approval_queue (lead_id, intent_class, status, sla_due_at_utc) VALUES (NULL, 'POSITIVE', "
               "'PENDING', %s)", (NOW - timedelta(minutes=5),))
    m = rm.refresh_rollup(pg_factory, "agency_self", NOW)
    codes = {c for c, _, _ in m["problems"]}
    assert {"SENDER_AUTH_PAUSED", "APPROVALS_OVERDUE"} <= codes


def test_sd13_overdue_approvals_are_escalated_exactly_once(pg):
    from inbox import approval_loop
    pg.execute("INSERT INTO approval_queue (intent_class, status, sla_due_at_utc) VALUES ('POSITIVE', 'PENDING', %s)",
               (NOW - timedelta(minutes=1),))
    pg.execute("INSERT INTO approval_queue (intent_class, status, sla_due_at_utc) VALUES ('POSITIVE', 'PENDING', %s)",
               (NOW + timedelta(minutes=20),))
    assert approval_loop.escalate_overdue(pg, NOW) == 1 and approval_loop.escalate_overdue(pg, NOW) == 0


def test_os4_event_bus_basics():
    seen = []
    handler = event_bus.subscribe("t", lambda e, p: seen.append(p))
    event_bus.subscribe("t", lambda e, p: 1 / 0)                      # a failing handler never blocks the rest
    assert event_bus.publish("t", processed=3) == 1 and seen == [{"processed": 3}]
    event_bus.unsubscribe("t", handler)
    assert event_bus.publish("t") == 0


def test_mailbox_health_rows_use_labels_not_addresses(pg):
    sid = add_sender(pg, "secret.name@gmail.example", daily_limit=15)
    from analytics import health_metrics
    row = health_metrics.mailboxes(pg, NOW)[0]
    assert row["sender"] == f"sender_{sid}" and "secret" not in str(row) and row["daily_cap"] == 15
