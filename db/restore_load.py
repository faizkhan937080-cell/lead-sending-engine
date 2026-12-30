"""Restore into an EMPTY (freshly migrated) database. One job: load the newest Drive backup into Postgres.

Used when the Neon project must be replaced (free compute quota gone). Run `python -m db.migrate` on the new
database first. Rows are inserted parents-first with ON CONFLICT DO NOTHING (safe to re-run). The four sending
gates (GLOBAL_SEND_ENABLED, DRY_RUN, APPROVAL_MODE, REPLY_MODE) are NEVER copied: they stay at the migration's
safe defaults and only the owner switches them (CLAUDE.md rule 3). Identity sequences are moved past the loaded ids.
Usage:  python -m db.restore_load
"""
import gzip
import json
import os
import sys

from adapters import drive_files
from adapters.google_drive import DriveAdapter
from core.logger import fail, get_logger
from db.backup import PREFIX
from db.connection import connect
from db.vault import _fernet
from engine.session import session

GATE_KEYS = {"GLOBAL_SEND_ENABLED", "DRY_RUN", "APPROVAL_MODE", "REPLY_MODE"}
FIRST = ("sender_accounts", "leads", "copy_angles", "copy_templates", "approval_queue", "outreach_messages")
log = get_logger("db.restore_load")


def parse(blob, key=None):
    """Yield (table, row) for every data line; the state snapshot and the manifest are skipped."""
    for line in gzip.decompress(_fernet(key).decrypt(blob)).split(b"\n"):
        if not line:
            continue
        item = json.loads(line)
        if item.get("manifest") or item.get("t") == "state_md":
            continue
        yield item["t"], item["r"]


def ordered(rows_by_table):
    rest = sorted(t for t in rows_by_table if t not in FIRST)
    return [t for t in FIRST if t in rows_by_table] + rest


def load_table(conn, table, rows, batch=500):
    """Insert in batches of `batch` rows (one round trip each; a row-by-row load over Neon took > 10 min)."""
    if table == "system_config":
        for row in rows:
            if row.get("key") not in GATE_KEYS:
                conn.execute("INSERT INTO system_config (key, value) VALUES (%s, %s) ON CONFLICT (key) DO UPDATE "
                             "SET value = EXCLUDED.value, updated_at = now()", (row["key"], row["value"]))
        return sum(1 for r in rows if r.get("key") not in GATE_KEYS)
    for i in range(0, len(rows), batch):
        conn.execute(f"INSERT INTO {table} SELECT * FROM json_populate_recordset(NULL::{table}, %s::json) "
                     "ON CONFLICT DO NOTHING", (json.dumps(rows[i:i + batch]),))
    return len(rows)


def fix_sequences(conn, tables):
    for t in tables:
        has_id = conn.execute("SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() "
                              "AND table_name = %s AND column_name = 'id' AND is_identity = 'YES'", (t,)).fetchone()
        if has_id:
            conn.execute(f"SELECT setval(pg_get_serial_sequence('{t}', 'id'), "
                         f"GREATEST((SELECT COALESCE(MAX(id), 0) FROM {t}), 1))")


def run(connect_fn, tenant_id, blob, key=None):
    grouped = {}
    for table, row in parse(blob, key):
        grouped.setdefault(table, []).append(row)
    counts = {}
    with session(connect_fn, tenant_id) as conn:
        for table in ordered(grouped):
            counts[table] = load_table(conn, table, grouped[table])
        fix_sequences(conn, counts)
    return counts


def main(env=None, connect_fn=connect):
    env = os.environ if env is None else env
    try:
        sess = DriveAdapter.from_env(env).session
        files = drive_files.list_files(sess, env["BACKUPS_FOLDER_ID"], PREFIX)
        if not files:
            raise RuntimeError("no backup found")
        counts = run(connect_fn, env.get("TENANT_ID", "agency_self"), drive_files.download(sess, files[0]["id"]))
    except Exception as exc:
        fail("db.restore_load", exc)
        return 1
    log.info("restore loaded", tables=len(counts), rows=sum(counts.values()))
    print({t: n for t, n in sorted(counts.items())})
    return 0


if __name__ == "__main__":
    sys.exit(main())
