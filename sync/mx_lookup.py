"""Cached MX lookup (X2). One job: which mail provider does a domain use? Cached 30 days.

The DB is only touched by read_cache()/save_cache(); resolve_many() uses no connection, so
slow DNS never keeps a Neon connection open.
"""
from concurrent.futures import ThreadPoolExecutor

import dns.exception
import dns.resolver

from safety.suppression import detect_seg

CACHE_DAYS = 30
PROVIDER_SUFFIXES = (("google.com", "google"), ("googlemail.com", "google"),
                     ("outlook.com", "microsoft"), ("zoho.com", "zoho"), ("zoho.in", "zoho"))


def provider_for(hosts):
    """Provider label for MX hosts: a SEG name, google/microsoft/zoho, other, or NO_MX."""
    seg = detect_seg(hosts)
    if seg:
        return seg
    for host in hosts:
        name = host.lower().rstrip(".")
        for suffix, provider in PROVIDER_SUFFIXES:
            if name == suffix or name.endswith("." + suffix):
                return provider
    return "other" if hosts else "NO_MX"


def lookup(domain, resolver=None):
    """(provider, is_seg) for a domain, or None when DNS itself failed (never cached)."""
    resolver = resolver or dns.resolver.Resolver()
    try:
        answer = resolver.resolve(domain, "MX")
        hosts = sorted(str(r.exchange).rstrip(".").lower() for r in answer)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        hosts = []
    except dns.exception.DNSException:
        return None
    return provider_for(hosts), detect_seg(hosts) is not None


def resolve_many(domains, resolver=None, workers=8):
    """{domain: (provider, is_seg)} for the domains that resolved; no DB connection needed."""
    domains = list(domains)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda d: lookup(d, resolver), domains))
    return {d: r for d, r in zip(domains, results) if r is not None}


def read_cache(conn, domains):
    rows = conn.execute(
        "SELECT domain, mx_provider, is_seg FROM mx_domain_cache WHERE domain = ANY(%s::text[]) "
        "AND checked_at_utc > now() - make_interval(days => %s)", (list(domains), CACHE_DAYS))
    return {d: (provider, is_seg) for d, provider, is_seg in rows.fetchall()}


def save_cache(conn, results):
    for domain, (provider, is_seg) in results.items():
        conn.execute(
            """INSERT INTO mx_domain_cache (domain, mx_provider, is_seg, checked_at_utc)
               VALUES (%s, %s, %s, now())
               ON CONFLICT (domain) DO UPDATE SET mx_provider = EXCLUDED.mx_provider,
                 is_seg = EXCLUDED.is_seg, checked_at_utc = now()""", (domain, provider, is_seg))
