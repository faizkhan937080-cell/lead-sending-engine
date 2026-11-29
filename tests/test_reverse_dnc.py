from datetime import datetime, timezone

from safety.suppression import add_suppression, email_sha256
from sync import export_dnc_to_sheet as ex
from sync import reverse_dnc as rd
from tests.helpers import FakeSheet, Tracker, add_lead


def flush(pg, sheet, **kw):
    return rd.flush(Tracker(pg), sheet, "SID", "agency_self", **kw)


def rows(sheet):
    return sheet.tabs[rd.TAB][1:]


def test_sheet_row_shapes():
    t = datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)
    assert rd.sheet_row("a@b.example", None, None, t) == ["a@b.example", "email", "2026-11-02"]
    assert rd.sheet_row(None, "b.example", None, t) == ["b.example", "domain", "2026-11-02"]
    assert rd.sheet_row(None, None, "abc", t) == ["sha256:abc", "email_sha256", "2026-11-02"]


def test_flush_appends_global_and_own_tenant_but_not_other_tenants(pg):
    add_suppression(pg, "agency_self", "EMAIL", "UNSUBSCRIBE", email="optout@c.example")
    add_suppression(pg, "agency_self", "DOMAIN", "VIP", domain="vip.example")
    add_suppression(pg, "other", "EMAIL", "HARD_BOUNCE", email="bounce@c.example")      # global
    add_suppression(pg, "other", "EMAIL", "UNSUBSCRIBE", email="theirs@c.example")      # other tenant
    sheet = FakeSheet()
    assert flush(pg, sheet) == 3
    assert sheet.tabs[rd.TAB][0] == rd.HEADER
    assert {r[0] for r in rows(sheet)} == {"optout@c.example", "vip.example", "bounce@c.example"}
    assert {r[1] for r in rows(sheet)} == {"email", "domain"}


def test_second_flush_sends_only_new_rows_append_only(pg):
    add_suppression(pg, "agency_self", "EMAIL", "UNSUBSCRIBE", email="a@c.example")
    sheet = FakeSheet()
    flush(pg, sheet)
    assert flush(pg, sheet) == 0
    add_suppression(pg, "agency_self", "EMAIL", "UNSUBSCRIBE", email="b@c.example")
    assert flush(pg, sheet) == 1
    assert [r[0] for r in rows(sheet)] == ["a@c.example", "b@c.example"]


def test_leads_marked_bounced_or_unsubscribed_are_promoted(pg):
    add_lead(pg, "bounced@c.example", status="BOUNCED")
    add_lead(pg, "left@c.example", status="UNSUBSCRIBED")
    add_lead(pg, "dnc@c.example", status="DNC")
    add_lead(pg, "fine@c.example", status="CONTACTED")
    sheet = FakeSheet()
    assert flush(pg, sheet) == 3
    assert {r[0] for r in rows(sheet)} == {"bounced@c.example", "left@c.example", "dnc@c.example"}
    tiers = dict(pg.execute("SELECT email_lower, suppression_tier FROM suppression_list").fetchall())
    assert tiers["bounced@c.example"] == "GLOBAL" and tiers["left@c.example"] == "TENANT_SCOPED"
    assert flush(pg, sheet) == 0            # promotion is idempotent


def test_erased_person_is_exported_by_hash_only(pg):
    pg.execute("INSERT INTO suppression_list (tenant_id, suppression_tier, scope, email_sha256, reason)"
               " VALUES ('agency_self', 'TENANT_SCOPED', 'EMAIL', %s, 'ERASURE')", (email_sha256("x@c.example"),))
    sheet = FakeSheet()
    flush(pg, sheet)
    assert rows(sheet)[0][0] == "sha256:" + email_sha256("x@c.example")
    assert "x@c.example" not in str(sheet.tabs)


def test_batches_of_five_hundred(pg, monkeypatch):
    monkeypatch.setattr(rd, "BATCH", 2)
    for i in range(5):
        add_suppression(pg, "agency_self", "EMAIL", "UNSUBSCRIBE", email=f"u{i}@c.example")
    sheet = FakeSheet()
    assert flush(pg, sheet) == 5 and len(rows(sheet)) == 5


def test_rotation_moves_to_a_new_tab_at_the_row_limit(monkeypatch):
    monkeypatch.setattr(ex, "ROTATION_ROWS", 6)
    sheet = FakeSheet()
    used = ex.append_rotating(sheet, "DNC", ["Value"], [[str(i)] for i in range(10)])
    assert used == ["DNC", "DNC_2"]
    assert len(sheet.tabs["DNC"]) == 6 and len(sheet.tabs["DNC_2"]) == 6   # header + 5 / header + 5
    assert [r[0] for r in sheet.tabs["DNC"][1:]] == ["0", "1", "2", "3", "4"]
    assert ex.append_rotating(sheet, "DNC", ["Value"], [["x"]]) == ["DNC_3"]
    assert [r[0] for r in sheet.tabs["DNC"][1:]] == ["0", "1", "2", "3", "4"]       # never edited


def test_tab_names_and_default_limit():
    assert ex.ROTATION_ROWS == 15000
    assert [ex.tab_name("D", i) for i in (1, 2, 3)] == ["D", "D_2", "D_3"]
