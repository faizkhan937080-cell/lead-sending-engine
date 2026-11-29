from sync import checkpoint as cp
from sync import mx_lookup as mx
from tests.helpers import FakeResolver, FakeSheet, HEADERS, person


def sheet(n):
    return FakeSheet({"T": [HEADERS] + [person(i) for i in range(1, n + 1)]})


def test_row_hash_ignores_trailing_blanks_only():
    assert cp.row_hash(["a", "b", "", " "]) == cp.row_hash(["a", "b"])
    assert cp.row_hash(["a", "b"]) != cp.row_hash(["b", "a"])
    assert cp.row_hash(["a", "", "b"]) != cp.row_hash(["a", "b"])


def test_checkpoint_roundtrip_and_default(pg):
    assert cp.read_checkpoint(pg, "S", "T") == (1, None)
    cp.write_checkpoint(pg, "S", "T", 40, "h1")
    cp.write_checkpoint(pg, "S", "T", 90, "h2")
    assert cp.read_checkpoint(pg, "S", "T") == (90, "h2")
    assert cp.read_checkpoint(pg, "S", "Other") == (1, None)


def test_cursor_unchanged_sheet_stays():
    s = sheet(10)
    h = cp.row_hash(s.tabs["T"][5 - 1])
    assert cp.locate_cursor(s, "T", 5, h) == 5


def test_cursor_heals_when_rows_inserted_above():
    s = sheet(10)
    h = cp.row_hash(s.tabs["T"][5 - 1])               # remembered: sheet row 5
    s.tabs["T"][1:1] = [person(100), person(101)]       # two rows pushed in above
    assert cp.locate_cursor(s, "T", 5, h) == 7


def test_cursor_heals_when_rows_deleted_above():
    s = sheet(10)
    h = cp.row_hash(s.tabs["T"][8 - 1])
    del s.tabs["T"][1:4]
    assert cp.locate_cursor(s, "T", 8, h) == 5


def test_cursor_restarts_when_remembered_row_is_gone():
    s = sheet(10)
    h = cp.row_hash(s.tabs["T"][5 - 1])
    del s.tabs["T"][5 - 1]
    assert cp.locate_cursor(s, "T", 5, h) == 1
    assert cp.locate_cursor(s, "T", 1, None) == 1 and cp.locate_cursor(s, "T", 0, "x") == 1


def test_provider_labels():
    assert mx.provider_for(["aspmx.l.google.com"]) == "google"
    assert mx.provider_for(["x.mail.protection.outlook.com"]) == "microsoft"
    assert mx.provider_for(["mx.zoho.in"]) == "zoho"
    assert mx.provider_for(["mx1.pphosted.com"]) == "proofpoint"
    assert mx.provider_for(["mail.weird.example"]) == "other"
    assert mx.provider_for([]) == "NO_MX"


def test_lookup_and_dns_failure_is_not_cached():
    r = FakeResolver({"a.example": ["aspmx.l.google.com."], "p.example": ["x.mimecast.com."]},
                     broken={"slow.example"})
    assert mx.lookup("a.example", r) == ("google", False)
    assert mx.lookup("p.example", r) == ("mimecast", True)
    assert mx.lookup("nxdomain.example", r) == ("NO_MX", False)
    assert mx.lookup("slow.example", r) is None
    assert mx.resolve_many(["a.example", "slow.example"], r) == {"a.example": ("google", False)}


def test_cache_save_read_and_thirty_day_expiry(pg):
    mx.save_cache(pg, {"a.example": ("google", False), "b.example": ("proofpoint", True)})
    got = mx.read_cache(pg, ["a.example", "b.example", "zzz.example"])
    assert got == {"a.example": ("google", False), "b.example": ("proofpoint", True)}
    pg.execute("UPDATE mx_domain_cache SET checked_at_utc = now() - interval '31 days' WHERE domain = 'a.example'")
    assert set(mx.read_cache(pg, ["a.example", "b.example"])) == {"b.example"}
