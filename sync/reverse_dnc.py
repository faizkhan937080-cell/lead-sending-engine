"""Reverse-DNC (S5, E4). One job: push hard bounces/opt-outs from Neon back to the Sheet.

Append-only flush of suppression rows (GLOBAL + this tenant) to the Do_Not_Contact tab, in
500-row batches, after first promoting leads marked BOUNCED / UNSUBSCRIBED / DNC into
suppression. Runs daily 05:30 IST (00:00 UTC) via .github/workflows/reverse_dnc.yml.
The cursor (last suppression id) lives in sync_checkpoints. A crash between the Sheet append
and the cursor save repeats up to one batch next run: harmless for an append-only DNC list.
Needs a DB role that may write GLOBAL suppression rows (the owner role, not the tenant role).
"""
import os
import sys

from core.logger import fail, get_logger
from db.connection import connect, set_tenant_context
from sync.checkpoint import write_checkpoint
from sync.export_dnc_to_sheet import append_rotating

TAB = "Do_Not_Contact"
HEADER = ["Value", "Type", "Added_On"]
BATCH = 500
log = get_logger("sync.reverse_dnc")

_PROMOTE = """
INSERT INTO suppression_list (tenant_id, suppression_tier, scope, email_lower, email_sha256, reason)
SELECT CASE WHEN status = 'BOUNCED' THEN NULL ELSE tenant_id END,
       CASE WHEN status = 'BOUNCED' THEN 'GLOBAL' ELSE 'TENANT_SCOPED' END, 'EMAIL', email_lower,
       encode(sha256(convert_to(email_lower, 'UTF8')), 'hex'),
       CASE status WHEN 'BOUNCED' THEN 'HARD_BOUNCE' WHEN 'UNSUBSCRIBED' THEN 'OPT_OUT' ELSE 'DNC' END
FROM leads WHERE tenant_id = %s AND status IN ('BOUNCED', 'UNSUBSCRIBED', 'DNC')
ON CONFLICT DO NOTHING"""


def sheet_row(email_lower, domain, sha, created_at):
    """[Value, Type, Added_On]; an erased person appears by hash only."""
    if email_lower:
        value, kind = email_lower, "email"
    elif domain:
        value, kind = domain, "domain"
    else:
        value, kind = f"sha256:{sha}", "email_sha256"
    return [value, kind, created_at.date().isoformat()]


def read_cursor(conn, sheet_id):
    row = conn.execute("SELECT last_synced_row FROM sync_checkpoints "
                       "WHERE sheet_id = %s AND tab_name = %s", (sheet_id, TAB)).fetchone()
    return row[0] if row else 0


def claim_batch(conn, tenant_id, sheet_id):
    """Promote lead statuses, then return (cursor, [(id, row), ...]) of unsent suppressions."""
    conn.execute(_PROMOTE, (tenant_id,))
    cursor = read_cursor(conn, sheet_id)
    found = conn.execute(
        """SELECT id, email_lower, company_domain, email_sha256, created_at FROM suppression_list
           WHERE id > %s AND (tenant_id = %s OR suppression_tier = 'GLOBAL') ORDER BY id LIMIT %s""",
        (cursor, tenant_id, BATCH)).fetchall()
    return [(r[0], sheet_row(*r[1:])) for r in found]


def flush(connect_fn, client, sheet_id, tenant_id="agency_self", max_batches=40):
    """Send pending suppressions to the Sheet; returns how many rows were appended."""
    appended = 0
    for _ in range(max_batches):
        with connect_fn() as conn, conn.transaction():
            set_tenant_context(conn, tenant_id)
            batch = claim_batch(conn, tenant_id, sheet_id)
        if not batch:
            break
        append_rotating(client, TAB, HEADER, [row for _, row in batch])
        with connect_fn() as conn, conn.transaction():
            write_checkpoint(conn, sheet_id, TAB, batch[-1][0], None)
        appended += len(batch)
        if len(batch) < BATCH:
            break
    return appended


def main():
    from adapters.google_drive import make_sheet_client
    try:
        total = flush(connect, make_sheet_client(), os.environ["LEAD_SHEET_ID"])
    except Exception as exc:
        fail("sync.reverse_dnc", exc)
        return 1
    log.info("reverse dnc done", appended=total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
