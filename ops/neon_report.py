"""Neon status report (PR #32). One job: print aggregate, PII-free numbers so the owner can verify the live database.

Prints mailbox handles (the part before @ of the owner's own mailboxes) with their status, lead counts per status,
the latest backup row and the newest table row counts. Never prints a lead email, a password, a reply or a URL.
"""
from db.connection import connect, set_tenant_context

TENANT = "agency_self"
TABLES = ("copy_angles", "copy_templates", "ml_outreach_outcomes", "ml_deliverability_snapshots", "ml_human_feedback")


def main():
    conn = connect()
    set_tenant_context(conn, TENANT)
    out = ["== mailboxes (handle, status, warmup_day, password-wiped)"]
    for h, st, d, wiped in conn.execute("SELECT split_part(split_part(email, '@', 1), '.', 1), status, warmup_day, sender_credentials_enc = 'gAAAAA-removed-mailbox' "
                                        "FROM sender_accounts ORDER BY id"):
        out.append(f"{h} {st} day={d} wiped={wiped}")
    out.append("== leads by status")
    out += [f"{s} {n}" for s, n in conn.execute("SELECT status, count(*) FROM leads GROUP BY 1 ORDER BY 1")]
    out.append("== last backup")
    row = conn.execute("SELECT created_at_utc, status, slot_used, size_bytes, left(sha256_checksum, 12), verified "
                       "FROM backup_runs ORDER BY id DESC LIMIT 1").fetchone()
    out.append(str(row))
    out.append("== table rows")
    for t in TABLES:
        found = conn.execute("SELECT to_regclass(%s)", (t,)).fetchone()[0]
        out.append(f"{t} {conn.execute(f'SELECT count(*) FROM {t}').fetchone()[0] if found else 'missing'}")
    print("\n".join(out))
    conn.rollback()


if __name__ == "__main__":
    main()
