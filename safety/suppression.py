"""Suppression checks and SEG detection (L4, X5, B3, A10, SD16). One job: may we contact them?

GLOBAL rows (hard bounces, spam traps, legal) apply to every tenant. TENANT_SCOPED rows
(opt-outs, VIPs, inbound leads) apply to one tenant. EMAIL rows match the address or its
SHA-256 (N1); DOMAIN rows match a company domain, but never a free-mail domain.
"""
import hashlib
from dataclasses import dataclass

from safety.freemail import domain_of, is_free_mail

GLOBAL_REASONS = frozenset({"HARD_BOUNCE", "SPAM_TRAP", "LEGAL"})
SEG_SUFFIXES = {"proofpoint": "pphosted.com", "mimecast": "mimecast.com",
                "barracuda": "barracudanetworks.com"}
FREE_GMAIL_SENDER_DOMAINS = frozenset({"gmail.com", "googlemail.com"})


@dataclass(frozen=True)
class SuppressionHit:
    tier: str
    scope: str
    reason: str | None


def normalize_email(email):
    return str(email or "").strip().lower()


def email_sha256(email):
    """N1: irreversible fingerprint of a normalized address."""
    return hashlib.sha256(normalize_email(email).encode("utf-8")).hexdigest()


def tier_for_reason(reason):
    """SD16: only bounce/trap/legal reasons may be global; everything else is per tenant."""
    return "GLOBAL" if str(reason or "").upper() in GLOBAL_REASONS else "TENANT_SCOPED"


def check_suppressed(conn, tenant_id, email, company_domain=None):
    """First matching rule as SuppressionHit, else None. GLOBAL wins over tenant rows."""
    email_l = normalize_email(email)
    domains = {d for d in (domain_of(email_l), domain_of(company_domain)) if d and not is_free_mail(d)}
    row = conn.execute(
        """SELECT suppression_tier, scope, reason FROM suppression_list
           WHERE (suppression_tier = 'GLOBAL' OR tenant_id = %s)
             AND ((scope = 'EMAIL' AND (email_lower = %s OR email_sha256 = %s))
               OR (scope = 'DOMAIN' AND company_domain = ANY(%s::text[])))
           ORDER BY (suppression_tier = 'GLOBAL') DESC LIMIT 1""",
        (tenant_id, email_l, email_sha256(email_l), sorted(domains))).fetchone()
    return SuppressionHit(*row) if row else None


def add_suppression(conn, tenant_id, scope, reason, email=None, domain=None, tier=None):
    """Insert one rule; True if new. Refuses to domain-suppress a free-mail domain (A10)."""
    tier = tier or tier_for_reason(reason)
    email_l, dom = normalize_email(email), domain_of(domain)
    if scope == "EMAIL" and not email_l:
        raise ValueError("EMAIL scope needs an email")
    if scope == "DOMAIN":
        if not dom:
            raise ValueError("DOMAIN scope needs a domain")
        if is_free_mail(dom):
            raise ValueError("free-mail domains can never be domain-suppressed")
    row = conn.execute(
        """INSERT INTO suppression_list (tenant_id, suppression_tier, scope, email_lower,
                                         company_domain, email_sha256, reason)
           VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING id""",
        (None if tier == "GLOBAL" else tenant_id, tier, scope,
         email_l if scope == "EMAIL" else None, dom if scope == "DOMAIN" else None,
         email_sha256(email_l) if scope == "EMAIL" else None, reason)).fetchone()
    return row is not None


def detect_seg(mx_hosts):
    """L4: provider name ('proofpoint', 'mimecast', 'barracuda') if any MX host is a SEG."""
    for host in mx_hosts or ():
        name = str(host).strip().lower().rstrip(".")
        for provider, suffix in SEG_SUFFIXES.items():
            if name == suffix or name.endswith("." + suffix):
                return provider
    return None


def seg_blocked(sender_email, mx_hosts=None, is_seg=None):
    """L4: free @gmail.com senders must not mail SEG-protected domains.

    Pass the MX hosts, or the cached mx_domain_cache.is_seg flag.
    """
    if domain_of(sender_email) not in FREE_GMAIL_SENDER_DOMAINS:
        return False
    return bool(is_seg) or detect_seg(mx_hosts) is not None
