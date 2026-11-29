"""Manual CSV import fallback (S7). One job: same pipeline as the sheet sync, from a CSV file.

Use when Google Sheets is unreachable. The CSV needs the same header names as the sheet.
No checkpoint is kept (re-importing is safe: dedup + protected statuses apply).
Usage:  python -m sync.csv_import path/to/leads.csv      (CSV files are git-ignored)
"""
import csv
import sys
from collections import Counter

from core.logger import fail, get_logger
from db.connection import connect
from sync.sync_bridge import BATCH_ROWS, resolve_mx_info, write_batch

SHEET_ID, TAB = "manual_csv", "csv_import"
log = get_logger("sync.csv_import")


def import_csv(connect_fn, path, tenant_id="agency_self", resolver=None):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        table = list(csv.reader(handle))
    if len(table) < 2:
        return {}
    headers, data = table[0], table[1:]
    totals = Counter()
    for start in range(0, len(data), BATCH_ROWS):
        chunk = data[start:start + BATCH_ROWS]
        numbered = [(start + 2 + i, row) for i, row in enumerate(chunk)]
        mx, fresh = resolve_mx_info(connect_fn, headers, chunk, resolver)
        totals.update(write_batch(connect_fn, tenant_id, SHEET_ID, TAB, headers, numbered, mx, fresh))
        totals["rows"] += len(chunk)
    return dict(totals)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: python -m sync.csv_import FILE.csv")
        return 2
    try:
        totals = import_csv(connect, argv[0])
    except Exception as exc:
        fail("sync.csv_import", exc)
        return 1
    log.info("csv import done", **totals)
    return 0


if __name__ == "__main__":
    sys.exit(main())
