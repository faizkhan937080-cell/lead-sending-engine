"""Sync bridge (S1-S4, S6-S7, X1-X3, X7-X8, E2, Z1, MA2). One job: Google Sheet -> Neon.

Claim-All-Then-Close (X7): every batch uses short DB sessions and never holds one open while
talking to Google or DNS:  (1) claim = read the checkpoint, close;  (2) read the sheet and
resolve MX with no connection;  (3) write = one transaction that takes the advisory lock (S6),
confirms the checkpoint did not move, upserts the rows, and advances the checkpoint (S4).
The lock is pg_try_advisory_xact_lock: session-level locks do not survive the Neon pooler.

connect_fn() must return a context manager yielding a connection (e.g. db.connection.connect).
"""
import os
import sys
from collections import Counter

from core.logger import fail, get_logger
from db.connection import connect, set_tenant_context
from safety.freemail import domain_of
from sync import mx_lookup
from sync.batch_writer import process_rows
from sync.checkpoint import locate_cursor, read_checkpoint, row_hash, touch_checkpoint, write_checkpoint
from sync.sheet_mapping import email_of

BATCH_ROWS = 500
DEFAULT_TAB = "Hot_Leads_Ready"
log = get_logger("sync.sync_bridge")


def resolve_mx_info(connect_fn, headers, rows, resolver=None):
    """Phase 2: cached MX from a short DB read, the rest by DNS. Returns (all, fresh)."""
    emails = (email_of(headers, r) for r in rows)
    domains = sorted({domain_of(e) for e in emails if e and "@" in e})
    if not domains:
        return {}, {}
    with connect_fn() as conn:
        cached = mx_lookup.read_cache(conn, domains)
    fresh = mx_lookup.resolve_many([d for d in domains if d not in cached], resolver)
    return {**cached, **fresh}, fresh


def write_batch(connect_fn, tenant_id, sheet_id, tab, headers, numbered, mx, fresh,
                expect=None, checkpoint=None):
    """Phase 3: one transaction. Returns counts, or None if locked/moved by another run."""
    with connect_fn() as conn, conn.transaction():
        set_tenant_context(conn, tenant_id)
        if expect is not None:
            got = conn.execute("SELECT pg_try_advisory_xact_lock(hashtext(%s))",
                               (f"sync:{sheet_id}:{tab}",)).fetchone()[0]
            if not got or read_checkpoint(conn, sheet_id, tab) != expect:
                return None
        mx_lookup.save_cache(conn, fresh)
        counts = process_rows(conn, tenant_id, sheet_id, tab, headers, numbered, mx)
        if checkpoint:
            write_checkpoint(conn, sheet_id, tab, *checkpoint)
    return counts


def run_sync(connect_fn, client, sheet_id, tab=DEFAULT_TAB, tenant_id="agency_self",
             max_batches=20, resolver=None):
    """Import new sheet rows in 500-row batches; returns summed counts."""
    totals = Counter()
    for _ in range(max_batches):
        with connect_fn() as conn:
            expect = read_checkpoint(conn, sheet_id, tab)
        cursor = locate_cursor(client, tab, *expect)
        headers, rows = client.read_rows(tab, cursor + 1, BATCH_ROWS)
        filled = [i for i, r in enumerate(rows) if any(str(c).strip() for c in r)]
        if not filled:
            with connect_fn() as conn:                  # PR #48: nothing new is still a healthy, fresh sync (dashboard S7)
                touch_checkpoint(conn, sheet_id, tab)
            break
        rows = rows[: filled[-1] + 1]
        mx, fresh = resolve_mx_info(connect_fn, headers, rows, resolver)
        numbered = [(cursor + 1 + i, r) for i, r in enumerate(rows)]
        checkpoint = (cursor + len(rows), row_hash(rows[-1]))
        counts = write_batch(connect_fn, tenant_id, sheet_id, tab, headers, numbered, mx, fresh,
                             expect=expect, checkpoint=checkpoint)
        if counts is None:
            totals["skipped_busy"] += 1
            break
        totals.update(counts)
        totals.update(batches=1, rows=len(rows))
        if len(rows) < BATCH_ROWS:
            break
    return dict(totals)


def main():
    from adapters.google_drive import make_sheet_client
    try:
        client = make_sheet_client()
        totals = run_sync(connect, client, os.environ["LEAD_SHEET_ID"])
    except Exception as exc:
        fail("sync.sync_bridge", exc)
        return 1
    log.info("sync done", **totals)
    return 0


if __name__ == "__main__":
    sys.exit(main())
