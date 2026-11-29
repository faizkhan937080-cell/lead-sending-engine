from datetime import datetime, timedelta, timezone

import psycopg

from sync import sync_bridge as sb
from tests.conftest import URL
from tests.helpers import FakeResolver, FakeSheet, HEADERS, Tracker, make_row, person

TAB, SID = "Hot_Leads_Ready", "SHEET1"
RES = FakeResolver({f"co{i}.example": ["aspmx.l.google.com."] for i in range(1, 40)})


def run(pg, sheet, **kw):
    return sb.run_sync(Tracker(pg), sheet, SID, TAB, resolver=RES, **kw)


def sheet_of(*rows, headers=HEADERS):
    return FakeSheet({TAB: [headers, *rows]})


def count(pg, sql="SELECT count(*) FROM leads"):
    return pg.execute(sql).fetchone()[0]


def test_imports_rows_and_advances_checkpoint(pg):
    out = run(pg, sheet_of(person(1), person(2), person(3)))
    assert out["inserted"] == 3 and out["rows"] == 3
    assert pg.execute("SELECT last_synced_row FROM sync_checkpoints").fetchone()[0] == 4
    lead = pg.execute("SELECT full_name, country_iso2, state_or_city, mx_provider, verification_tier,"
                      " status FROM leads WHERE email_lower = 'p1@co1.example'").fetchone()
    assert lead == ("Person Number1", "US", "TX", "google", "TIER_1_DIRECT", "NEW")


def test_second_run_is_incremental_and_idempotent(pg):
    s = sheet_of(person(1), person(2))
    run(pg, s)
    assert run(pg, s) == {}                                   # nothing new
    s.tabs[TAB] += [person(3), person(4)]
    out = run(pg, s)
    assert out["inserted"] == 2 and count(pg) == 4


def test_reordered_sheet_columns_still_map_correctly(pg):
    order = list(reversed(range(len(HEADERS))))
    headers = [HEADERS[i] for i in order]
    row = person(1)
    run(pg, sheet_of([row[i] for i in order], headers=headers))
    assert pg.execute("SELECT full_name, role_title, company_domain FROM leads").fetchone() == (
        "Person Number1", "CMO", "co1.example")


def test_bad_rows_go_to_dead_letter_and_good_rows_still_import(pg):
    rows = [person(1), make_row(Email="nope"), make_row(Email=""), person(2, Email_Status="Unverified"),
            person(3)]
    out = run(pg, sheet_of(*rows))
    assert out["inserted"] == 2 and out["dead_letter"] == 3
    got = pg.execute("SELECT row_number, error_reason FROM sync_dead_letter ORDER BY row_number").fetchall()
    assert got == [(3, "invalid email format"), (4, "missing email"), (5, "unknown verification tier")]
    assert not any("@" in reason for _, reason in got)
    assert pg.execute("SELECT raw_payload_json->>'_tab' FROM sync_dead_letter LIMIT 1").fetchone()[0] == TAB


def test_ma2_same_email_twice_is_one_lead(pg):
    a, b = person(1), person(1, Lead_Score="99")
    out = run(pg, sheet_of(a, b))
    assert out["inserted"] == 1 and out["updated"] == 1 and count(pg) == 1
    assert count(pg, "SELECT lead_score FROM leads") == 99


def test_ma2_same_person_second_email_is_not_a_new_lead(pg):
    first = make_row(Email="jane@acme.example", Full_Name="Jane Doe", Website_Domain="acme.example")
    second = make_row(Email="jane.doe@acme.example", Full_Name="jane  doe", Website_Domain="acme.example")
    out = run(pg, sheet_of(first, second))
    assert out["inserted"] == 1 and out["duplicate_person"] == 1
    assert count(pg, "SELECT email_lower FROM leads") == "jane@acme.example"


def test_ma2_dedup_is_per_tenant(pg):
    run(pg, sheet_of(person(1)))
    sb.run_sync(Tracker(pg), sheet_of(person(1)), "SHEET2", TAB, tenant_id="t2", resolver=RES)
    assert count(pg) == 2


def test_s3_protected_statuses_are_never_overwritten(pg):
    for status in ("CONTACTED", "REPLIED", "BOUNCED", "UNSUBSCRIBED", "DNC", "EXHAUSTED_COOLDOWN"):
        pg.execute("DELETE FROM leads"); pg.execute("DELETE FROM sync_checkpoints")
        run(pg, sheet_of(person(1)))
        pg.execute("UPDATE leads SET status = %s, full_name = 'Original'", (status,))
        pg.execute("DELETE FROM sync_checkpoints")             # force re-import of the same row
        out = run(pg, sheet_of(person(1, Lead_Score="1", Full_Name="Changed")))
        assert out["protected"] == 1, status
        assert pg.execute("SELECT status, full_name FROM leads").fetchone() == (status, "Original")


def test_mx_is_cached_and_not_looked_up_twice(pg):
    s = sheet_of(person(1), person(2))
    run(pg, s)
    assert count(pg, "SELECT count(*) FROM mx_domain_cache") == 2
    r2 = FakeResolver()
    s.tabs[TAB].append(person(1, Lead_ID="again", Email="x@co1.example"))
    sb.run_sync(Tracker(pg), s, SID, TAB, resolver=r2)
    assert r2.calls == []


def test_no_db_connection_is_open_while_reading_the_sheet(pg, monkeypatch):
    monkeypatch.setattr(sb, "BATCH_ROWS", 3)
    tracker = Tracker(pg)
    s = FakeSheet({TAB: [HEADERS, *[person(i) for i in range(1, 8)]]}, tracker=tracker)
    sb.run_sync(tracker, s, SID, TAB, resolver=RES)            # FakeSheet asserts on every read
    assert s.reads >= 2 and tracker.opened >= 3 and tracker.open == 0


def test_batches_of_five_hundred_rows_are_walked_in_order(pg, monkeypatch):
    monkeypatch.setattr(sb, "BATCH_ROWS", 5)
    out = run(pg, sheet_of(*[person(i) for i in range(1, 13)]))
    assert out["batches"] == 3 and out["inserted"] == 12
    assert pg.execute("SELECT last_synced_row FROM sync_checkpoints").fetchone()[0] == 13


def test_busy_advisory_lock_skips_the_run(pg):
    with psycopg.connect(URL, autocommit=True) as other:
        other.execute("SELECT pg_advisory_lock(hashtext(%s))", (f"sync:{SID}:{TAB}",))
        out = run(pg, sheet_of(person(1)))
        other.execute("SELECT pg_advisory_unlock(hashtext(%s))", (f"sync:{SID}:{TAB}",))
    assert out == {"skipped_busy": 1} and count(pg) == 0
    assert run(pg, sheet_of(person(1)))["inserted"] == 1


def test_moved_checkpoint_aborts_the_write(pg):
    from sync.checkpoint import write_checkpoint
    write_checkpoint(pg, SID, TAB, 9, "someone-else")
    out = sb.write_batch(Tracker(pg), "agency_self", SID, TAB, HEADERS, [(2, person(1))], {}, {},
                         expect=(1, None), checkpoint=(2, "h"))
    assert out is None and count(pg) == 0


def test_sheet_inserts_above_cursor_do_not_reimport_or_skip(pg):
    s = sheet_of(person(1), person(2), person(3))
    run(pg, s)
    s.tabs[TAB][1:1] = [person(20), person(21)]               # rows inserted above the cursor
    s.tabs[TAB].append(person(4))
    out = run(pg, s)
    assert out["inserted"] == 1 and count(pg) == 4 and out.get("updated", 0) == 0
