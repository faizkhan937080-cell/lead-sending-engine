from datetime import datetime, timedelta, timezone

from sync import sync_bridge as sb
from tests.helpers import FakeResolver, FakeSheet, HEADERS, Tracker, person

TAB, SID = "Hot_Leads_Ready", "SHEET1"
RES = FakeResolver({f"co{i}.example": ["aspmx.l.google.com."] for i in range(1, 40)})


def run(pg, sheet, **kw):
    return sb.run_sync(Tracker(pg), sheet, SID, TAB, resolver=RES, **kw)


def sheet_of(*rows, headers=HEADERS):
    return FakeSheet({TAB: [headers, *rows]})


def count(pg, sql="SELECT count(*) FROM leads"):
    return pg.execute(sql).fetchone()[0]


def test_suppressed_email_arrives_as_dnc(pg):
    pg.execute("INSERT INTO suppression_list (tenant_id, suppression_tier, scope, email_lower, reason)"
               " VALUES (NULL, 'GLOBAL', 'EMAIL', 'p1@co1.example', 'HARD_BOUNCE')")
    out = run(pg, sheet_of(person(1), person(2)))
    assert out["held"] == 1
    assert count(pg, "SELECT status FROM leads WHERE email_lower = 'p1@co1.example'") == "DNC"


def test_country_holds_are_set_not_dropped(pg):
    rows = [person(1, Location_Country="Canada"), person(2, Location_Country="UK", Email="a@gmail.com"),
            person(3, Location_Country="Germany")]
    run(pg, sheet_of(*rows))
    got = dict(pg.execute("SELECT full_name, status FROM leads").fetchall())
    assert got == {"Person Number1": "COUNTRY_BLOCKED_HOLD", "Person Number2": "UK_PECR_FREEMAIL_BLOCK",
                   "Person Number3": "COUNTRY_BLOCKED_HOLD"}


def test_india_dpdp_strict_mode(pg):
    pg.execute("UPDATE system_config SET value = 'true' WHERE key = 'INDIA_DPDP_STRICT_MODE'")
    rows = [person(1, Location_Country="India", Email_Source="Pattern_Guess"),
            person(2, Location_Country="India", Email_Source="Scraped_Direct")]
    run(pg, sheet_of(*rows))
    assert dict(pg.execute("SELECT full_name, status FROM leads").fetchall()) == {
        "Person Number1": "INDIA_DPDP_HOLD", "Person Number2": "NEW"}


def test_old_verification_date_marks_stale(pg):
    old = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    new = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    headers = [*HEADERS, "Verified_At"]
    run(pg, sheet_of([*person(1), old], [*person(2), new], headers=headers))
    assert dict(pg.execute("SELECT full_name, status FROM leads").fetchall()) == {
        "Person Number1": "STALE_REVERIFY_REQUIRED", "Person Number2": "NEW"}


