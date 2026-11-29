"""Lead upsert with dual dedup (MA2, S3). One job: insert or enrich exactly one lead row.

A lead is the same human if EITHER (tenant_id, email_lower) OR (tenant_id, person_fingerprint)
matches. A second email for a known human never creates a second lead. Leads already
CONTACTED / REPLIED / BOUNCED / UNSUBSCRIBED / DNC (or in cooldown) are never touched.
"""
from sync.statuses import EXPIRED, NEW, PROTECTED_STATUSES, STALE

COLUMNS = (
    "lead_id_ext", "email_lower", "person_fingerprint", "full_name", "role_title",
    "department_track", "company_name", "company_domain", "industry_tag", "country_iso2",
    "state_or_city", "verification_tier", "mx_provider", "source_platform", "signal_category",
    "evidence_snippet", "audit_fact", "source_url", "extracted_at", "verified_at", "lead_score",
    "status")
_NOW_IF_MISSING = ("extracted_at", "verified_at")
_INSERT = (
    "INSERT INTO leads (tenant_id, " + ", ".join(COLUMNS) + ") VALUES (%s, "
    + ", ".join("COALESCE(%s, now())" if c in _NOW_IF_MISSING else "%s" for c in COLUMNS)
    + ") ON CONFLICT DO NOTHING RETURNING id")
_UPDATE = (
    "UPDATE leads SET " + ", ".join(
        "status = %s" if c == "status" else f"{c} = COALESCE(%s, {c})"
        for c in COLUMNS if c != "email_lower") + ", updated_at = now() WHERE id = %s")


def find_existing(conn, tenant_id, email_lower, fingerprint):
    """The matching lead as (id, status, email_lower), preferring an exact email match."""
    return conn.execute(
        """SELECT id, status, email_lower FROM leads
           WHERE tenant_id = %s AND (email_lower = %s
                 OR (%s::text IS NOT NULL AND person_fingerprint = %s))
           ORDER BY (email_lower = %s) DESC LIMIT 1""",
        (tenant_id, email_lower, fingerprint, fingerprint, email_lower)).fetchone()


def upsert_lead(conn, tenant_id, lead):
    """Returns inserted | updated | protected | duplicate_person | duplicate."""
    found = find_existing(conn, tenant_id, lead["email_lower"], lead.get("person_fingerprint"))
    if found is None:
        row = conn.execute(_INSERT, (tenant_id, *(lead.get(c) for c in COLUMNS))).fetchone()
        return "inserted" if row else "duplicate"
    lead_id, status, existing_email = found
    if status in PROTECTED_STATUSES:
        return "protected"
    if existing_email != lead["email_lower"]:
        return "duplicate_person"
    new_status = lead["status"]
    if new_status == NEW and status in (STALE, EXPIRED) and lead.get("verified_at") is None:
        new_status = status  # no fresh verification date: stay flagged
    values = [new_status if c == "status" else lead.get(c) for c in COLUMNS if c != "email_lower"]
    conn.execute(_UPDATE, (*values, lead_id))
    return "updated"
