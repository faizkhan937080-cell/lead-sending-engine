"""DPDP/GDPR right-to-erasure (N1). One job: wipe every trace of an email, keep only its hash.

Usage:  python -m db.erase_lead --email person@example.com [--tenant agency_self]

Deletes the lead and its messages and approval items, any dead-letter rows that contain the
address, and replaces suppression rows with hash-only ones, so the person stays suppressed
without us holding their address. Prints counts only. Copies kept in Google Sheets must be
removed there by hand.
"""
import argparse
import sys

from core.logger import fail, get_logger
from db.connection import connect, set_tenant_context
from safety.suppression import email_sha256, normalize_email

log = get_logger("db.erase_lead")


def _delete(conn, sql, params):
    return conn.execute(sql + " RETURNING 1", params).rowcount


def erase_lead(conn, tenant_id, email):
    """Erase one address inside a single transaction; returns row counts per table."""
    email_l, sha = normalize_email(email), email_sha256(email)
    if "@" not in email_l:
        raise ValueError("a full email address is required")
    with conn.transaction():
        set_tenant_context(conn, tenant_id)
        ids = [r[0] for r in conn.execute(
            "SELECT id FROM leads WHERE tenant_id = %s AND email_lower = %s",
            (tenant_id, email_l)).fetchall()]
        counts = {
            "outreach_messages": _delete(
                conn, "DELETE FROM outreach_messages WHERE tenant_id = %s AND lead_id = ANY(%s)",
                (tenant_id, ids)),
            "approval_queue": _delete(
                conn, "DELETE FROM approval_queue WHERE tenant_id = %s "
                "AND (lead_id = ANY(%s) OR lower(from_email) = %s)", (tenant_id, ids, email_l)),
            "leads": _delete(
                conn, "DELETE FROM leads WHERE tenant_id = %s AND id = ANY(%s)", (tenant_id, ids)),
            "dead_letter": _delete(
                conn, "DELETE FROM sync_dead_letter "
                "WHERE position(%s in lower(raw_payload_json::text)) > 0", (email_l,)),
        }
        tiers = {r[0] for r in conn.execute(
            "DELETE FROM suppression_list WHERE email_lower = %s "
            "AND (tenant_id = %s OR suppression_tier = 'GLOBAL') RETURNING suppression_tier",
            (email_l, tenant_id)).fetchall()}
        insert = ("INSERT INTO suppression_list (tenant_id, suppression_tier, scope, email_sha256, "
                  "reason) VALUES (%s, %s, 'EMAIL', %s, 'ERASURE') ON CONFLICT DO NOTHING")
        conn.execute(insert, (tenant_id, "TENANT_SCOPED", sha))
        if "GLOBAL" in tiers:
            conn.execute(insert, (None, "GLOBAL", sha))
        conn.execute(
            "INSERT INTO admin_audit_log (tenant_id, actor_email, action, target_id) "
            "VALUES (%s, 'system', 'ERASE_LEAD', %s)", (tenant_id, sha[:16]))
    log.info("lead erased", **counts)
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser(description="Erase all PII for one email address.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--tenant", default="agency_self")
    args = parser.parse_args(argv)
    try:
        with connect() as conn:
            erase_lead(conn, args.tenant, args.email)
    except Exception as exc:
        fail("db.erase_lead", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
