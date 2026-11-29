"""Sending preflight (L1, X6). One job: DNS auth + domain reputation + Drive access checks.

Checks SPF, DKIM, DMARC, the Spamhaus DBL listing, and that the service account can edit the
three Drive resources (Extraction Sheet, Screenshots/, Backups/). A check we cannot verify
counts as not passed, except Spamhaus: public resolvers are often refused, so that is a warning.
"""
from dataclasses import dataclass

import dns.exception
import dns.resolver

OK, FAIL, UNKNOWN = "OK", "FAIL", "UNKNOWN"
DKIM_SELECTORS = ("google", "default", "selector1", "selector2", "k1", "s1", "mail")
DBL_ZONE = "dbl.spamhaus.org"
DRIVE_RESOURCES = ("Extraction Sheet", "Screenshots/", "Backups/")


@dataclass(frozen=True)
class Check:
    name: str
    status: str
    detail: str = ""


def _resolver():
    resolver = dns.resolver.Resolver()
    resolver.lifetime = 5.0
    return resolver


def _values(resolver, name, rtype):
    """Record values as text; [] when the name or type does not exist; DNSException on trouble."""
    try:
        answer = resolver.resolve(name, rtype)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return []
    out = []
    for rec in answer:
        strings = getattr(rec, "strings", None)
        out.append(b"".join(strings).decode("utf-8", "replace") if strings else str(rec).strip('"'))
    return out


def _txt_check(name, resolver, qname, prefix, missing):
    try:
        hits = [v for v in _values(resolver, qname, "TXT") if v.lower().startswith(prefix)]
    except dns.exception.DNSException as exc:
        return Check(name, UNKNOWN, type(exc).__name__)
    return Check(name, OK) if hits else Check(name, FAIL, missing)


def check_spf(domain, resolver):
    return _txt_check("spf", resolver, domain, "v=spf1", "no SPF record")


def check_dmarc(domain, resolver):
    return _txt_check("dmarc", resolver, f"_dmarc.{domain}", "v=dmarc1", "no DMARC record")


def check_dkim(domain, resolver, selectors=DKIM_SELECTORS):
    try:
        for selector in selectors:
            if any("p=" in v for v in _values(resolver, f"{selector}._domainkey.{domain}", "TXT")):
                return Check("dkim", OK, selector)
    except dns.exception.DNSException as exc:
        return Check("dkim", UNKNOWN, type(exc).__name__)
    return Check("dkim", FAIL, "no DKIM key at known selectors")


def check_spamhaus_dbl(domain, resolver):
    try:
        codes = _values(resolver, f"{domain}.{DBL_ZONE}", "A")
    except dns.exception.DNSException as exc:
        return Check("spamhaus_dbl", UNKNOWN, type(exc).__name__)
    if not codes:
        return Check("spamhaus_dbl", OK)
    if any(c.startswith("127.255.255.") for c in codes):
        return Check("spamhaus_dbl", UNKNOWN, "query refused by Spamhaus")
    return Check("spamhaus_dbl", FAIL, "domain is listed")


def check_drive(drive, resource_ids):
    """X6: `drive.can_edit(resource_id)` must be True for all three resources."""
    checks = []
    for name in DRIVE_RESOURCES:
        rid = (resource_ids or {}).get(name)
        try:
            ok = bool(rid) and bool(drive.can_edit(rid))
        except Exception as exc:  # any client error means we cannot prove access
            checks.append(Check(f"drive:{name}", UNKNOWN, type(exc).__name__))
            continue
        checks.append(Check(f"drive:{name}", OK if ok else FAIL, "" if ok else "no editor access"))
    return checks


def run_preflight(domain, drive, resource_ids, resolver=None):
    resolver = resolver or _resolver()
    return [check_spf(domain, resolver), check_dkim(domain, resolver),
            check_dmarc(domain, resolver), check_spamhaus_dbl(domain, resolver),
            *check_drive(drive, resource_ids)]


def preflight_ok(checks):
    """Pass only if every check is OK (a Spamhaus 'cannot tell' is tolerated)."""
    return bool(checks) and all(
        c.status == OK or (c.name == "spamhaus_dbl" and c.status == UNKNOWN) for c in checks)
