from types import SimpleNamespace

import dns.exception
import dns.resolver

from safety import preflight as pf

IDS = {"Extraction Sheet": "s1", "Screenshots/": "f1", "Backups/": "f2"}


class TxtResolver:
    """Maps query name -> TXT strings (or A strings); missing names are NXDOMAIN."""

    def __init__(self, records=None, error=None):
        self.records, self.error = records or {}, error

    def resolve(self, name, rtype):
        if self.error:
            raise self.error
        if name not in self.records:
            raise dns.resolver.NXDOMAIN()
        return [SimpleNamespace(strings=[v.encode()]) for v in self.records[name]]


class Drive:
    def __init__(self, deny=(), boom=()):
        self.deny, self.boom = set(deny), set(boom)

    def can_edit(self, rid):
        if rid in self.boom:
            raise RuntimeError("api down")
        return rid not in self.deny


GOOD = {"acme.example": ["v=spf1 include:_spf.google.com ~all"],
        "_dmarc.acme.example": ["v=DMARC1; p=none"],
        "google._domainkey.acme.example": ["v=DKIM1; k=rsa; p=ABC"]}


class StrA(str):
    """A-record stand-in: str() gives the address, no .strings attribute."""


class ResolverWithA(TxtResolver):
    def resolve(self, name, rtype):
        if self.error:
            raise self.error
        if rtype == "A":
            if name not in self.records:
                raise dns.resolver.NXDOMAIN()
            return [StrA(v) for v in self.records[name]]
        return super().resolve(name, rtype)


def test_all_good_passes():
    checks = pf.run_preflight("acme.example", Drive(), IDS, resolver=ResolverWithA(GOOD))
    assert [c.status for c in checks] == ["OK"] * 7 and pf.preflight_ok(checks)


def test_missing_records_fail():
    r = ResolverWithA({})
    assert pf.check_spf("acme.example", r).status == "FAIL"
    assert pf.check_dmarc("acme.example", r).status == "FAIL"
    assert pf.check_dkim("acme.example", r).status == "FAIL"


def test_wrong_txt_does_not_count_as_spf():
    r = ResolverWithA({"acme.example": ["google-site-verification=abc"]})
    assert pf.check_spf("acme.example", r).status == "FAIL"


def test_dkim_found_on_other_selector():
    r = ResolverWithA({"selector1._domainkey.acme.example": ["v=DKIM1; p=XYZ"]})
    c = pf.check_dkim("acme.example", r)
    assert c.status == "OK" and c.detail == "selector1"


def test_dns_trouble_is_unknown_not_ok():
    r = ResolverWithA(error=dns.exception.Timeout())
    for fn in (pf.check_spf, pf.check_dmarc, pf.check_dkim, pf.check_spamhaus_dbl):
        assert fn("acme.example", r).status == "UNKNOWN"


def test_spamhaus_listed_fails_and_refusal_is_tolerated():
    listed = ResolverWithA({"acme.example.dbl.spamhaus.org": ["127.0.1.2"]})
    refused = ResolverWithA({"acme.example.dbl.spamhaus.org": ["127.255.255.254"]})
    assert pf.check_spamhaus_dbl("acme.example", listed).status == "FAIL"
    assert pf.check_spamhaus_dbl("acme.example", refused).status == "UNKNOWN"
    checks = pf.run_preflight("acme.example", Drive(), IDS, resolver=ResolverWithA(
        {**GOOD, "acme.example.dbl.spamhaus.org": ["127.255.255.254"]}))
    assert pf.preflight_ok(checks)
    bad = pf.run_preflight("acme.example", Drive(), IDS, resolver=listed)
    assert not pf.preflight_ok(bad)


def test_drive_needs_all_three_resources():
    assert all(c.status == "OK" for c in pf.check_drive(Drive(), IDS))
    out = pf.check_drive(Drive(deny={"f1"}), IDS)
    assert [c.status for c in out] == ["OK", "FAIL", "OK"]
    missing = pf.check_drive(Drive(), {"Extraction Sheet": "s1"})
    assert [c.status for c in missing] == ["OK", "FAIL", "FAIL"]
    crash = pf.check_drive(Drive(boom={"s1"}), IDS)
    assert crash[0].status == "UNKNOWN" and "api down" not in crash[0].detail


def test_one_failed_drive_check_blocks_preflight():
    checks = pf.run_preflight("acme.example", Drive(deny={"f2"}), IDS, resolver=ResolverWithA(GOOD))
    assert not pf.preflight_ok(checks)


def test_empty_checks_never_pass():
    assert pf.preflight_ok([]) is False
