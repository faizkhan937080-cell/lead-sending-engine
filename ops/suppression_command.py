"""Dashboard command ADD_SUPPRESSION (PR #14). One job: add ONE tenant-scoped rule, never a free-mail domain.

The worker re-checks everything the form checked: the form is a convenience, this is the gate.
The result is a short code (never the address or domain).
"""
import re

from db.connection import set_tenant_context
from safety.freemail import domain_of, is_free_mail
from safety.suppression import add_suppression, normalize_email

REASON = "DASHBOARD_MANUAL"
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
DOMAIN_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def add_rule(tenant_id, payload, env, connect_fn):
    scope, value = str(payload.get("scope", "")).upper(), str(payload.get("value", ""))
    if scope == "EMAIL":
        email = normalize_email(value)
        if not EMAIL_RE.match(email):
            return "BAD_VALUE"
        args = {"email": email}
    elif scope == "DOMAIN":
        domain = domain_of(value.lstrip("@"))
        if "@" in value.strip().lstrip("@") or not DOMAIN_RE.match(domain):
            return "BAD_VALUE"
        if is_free_mail(domain):
            return "REJECTED_FREEMAIL"
        args = {"domain": domain}
    else:
        return "BAD_SCOPE"
    with connect_fn() as conn, conn.transaction():
        set_tenant_context(conn, tenant_id)
        added = add_suppression(conn, tenant_id, scope, REASON, tier="TENANT_SCOPED", **args)
    return "ADDED" if added else "ALREADY_SUPPRESSED"
