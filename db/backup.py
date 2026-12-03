"""Weekly backup + 90-day body archival (X20). One job: copy the database to Drive, then slim it down.

1. Dump the business tables to JSON-lines, gzip, and Fernet-encrypt (FERNET_MASTER_KEY) -> Backups/ folder (overwrites the oldest owner-made `lse-backup-slot-N` file if any exist, else a new file).
   Sender credentials are never dumped. The last line is a manifest (row counts + sha256).
2. ONLY after the upload worked: message bodies older than 90 days are cleared from the live database
   (they are inside the backup) and old inbox bookkeeping is pruned.
3. Database size >= 750 MB -> one urgent ntfy alert.
"""
import gzip
import hashlib
import io
import json
import os
import sys
from datetime import datetime, timedelta, timezone

from adapters import drive_files
from adapters.google_drive import DriveAdapter
from core.logger import fail, get_logger
from db.connection import connect
from db.vault import _fernet
from engine.session import session
from ops import ntfy_client

TABLES = ("leads", "outreach_messages", "approval_queue", "suppression_list", "copy_brain_stats",
          "sender_accounts", "system_config", "dashboard_daily_rollups", "admin_audit_log", "company_locks")
EXCLUDE = {"sender_accounts": ("sender_credentials_enc",)}
ARCHIVE_DAYS, SIZE_ALERT_BYTES, PREFIX = 90, 750 * 1024 * 1024, "lse-backup-"
log = get_logger("db.backup")


def columns(conn, table):
    rows = conn.execute("SELECT column_name FROM information_schema.columns WHERE table_schema = current_schema() "
                        "AND table_name = %s ORDER BY ordinal_position", (table,)).fetchall()
    return [r[0] for r in rows if r[0] not in EXCLUDE.get(table, ())]


def dump(conn, now):
    """(gzip bytes of JSON-lines + manifest line, manifest dict)."""
    buf, counts, digest = io.BytesIO(), {}, hashlib.sha256()
    with gzip.GzipFile(fileobj=buf, mode="wb") as gz:
        for table in TABLES:
            cols = ", ".join(columns(conn, table))
            counts[table] = 0
            with conn.cursor(name=f"bk_{table}") as cur:
                cur.execute(f"SELECT row_to_json(t) FROM (SELECT {cols} FROM {table}) t")
                while batch := cur.fetchmany(1000):
                    for (row,) in batch:
                        line = json.dumps({"t": table, "r": row}, default=str, sort_keys=True).encode() + b"\n"
                        digest.update(line)
                        gz.write(line)
                        counts[table] += 1
        manifest = {"manifest": True, "created_utc": now.isoformat(), "counts": counts, "sha256": digest.hexdigest()}
        gz.write(json.dumps(manifest).encode() + b"\n")
    return buf.getvalue(), manifest


def seal(raw, key=None):
    return _fernet(key).encrypt(raw)


def archive_bodies(conn, now):
    """X20: clear bodies older than 90 days (already inside the backup). Returns rows cleared."""
    cutoff = now - timedelta(days=ARCHIVE_DAYS)
    done = conn.execute("UPDATE outreach_messages SET body_text = NULL WHERE sent_at_utc < %s AND body_text IS NOT NULL "
                        "RETURNING 1", (cutoff,)).rowcount
    done += conn.execute("UPDATE approval_queue SET reply_full_text = NULL, reply_visible_text = NULL, draft_body = NULL "
                         "WHERE created_at < %s AND status <> 'PENDING' AND reply_full_text IS NOT NULL RETURNING 1",
                         (cutoff,)).rowcount
    conn.execute("DELETE FROM inbox_seen WHERE seen_at_utc < %s", (now - timedelta(days=120),))
    return done


def run(connect_fn, tenant_id, folder_id, drive_session, now, notifier=ntfy_client.urgent, env=None, key=None):
    with session(connect_fn, tenant_id) as conn:
        raw, manifest = dump(conn, now)
        size = conn.execute("SELECT pg_database_size(current_database())").fetchone()[0]
    name = f"{PREFIX}{now:%Y%m%d-%H%M}.jsonl.gz.enc"
    file_id = drive_files.store(drive_session, folder_id, name, seal(raw, key))
    with session(connect_fn, tenant_id) as conn:
        cleared = archive_bodies(conn, now)
    if size >= SIZE_ALERT_BYTES:
        notifier("Database is getting full", f"Database size is {size // (1024 * 1024)} MB (alert at 750 MB).", env=env)
    return {"file_id": file_id, "rows": sum(manifest["counts"].values()), "cleared": cleared, "db_mb": size // 1048576}


def main(env=None, connect_fn=connect):
    env = os.environ if env is None else env
    try:
        out = run(connect_fn, env.get("TENANT_ID", "agency_self"), env["BACKUPS_FOLDER_ID"],
                  DriveAdapter.from_env(env).session, datetime.now(timezone.utc), env=env)
    except Exception as exc:
        fail("db.backup", exc)
        ntfy_client.urgent("Backup failed", "The weekly backup did not finish.", env=env)
        return 1
    log.info("backup done", rows=out["rows"], cleared=out["cleared"], db_mb=out["db_mb"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
