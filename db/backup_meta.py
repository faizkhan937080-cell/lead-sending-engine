"""Backup bookkeeping (PR #28). One job: the extra tables, the STATE.md snapshot, the schema version and the Neon run log."""
import json
from pathlib import Path

EXTRA_TABLES = ("warmup_reply_queue", "seed_placement_logs", "ops_events", "dashboard_commands", "sync_checkpoints",
               "warmup_sends", "bot_feedback_rules", "ai_reply_settings", "ai_reply_queue")
STATE_FILE = Path(__file__).resolve().parent.parent / "STATE.md"


def tables_present(conn, wanted):
    have = {r[0] for r in conn.execute("SELECT table_name FROM information_schema.tables "
                                       "WHERE table_schema = current_schema()").fetchall()}
    return tuple(t for t in wanted if t in have)


def state_snapshot(path=STATE_FILE):
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError:
        return ""


def schema_version(conn):
    """The applied migration names, oldest first (the newest one is the version)."""
    return [r[0] for r in conn.execute("SELECT name FROM schema_migrations ORDER BY name").fetchall()]


def record(conn, tenant_id, status, slot=None, size=0, sha=None, verified=False, version=None, counts=None):
    conn.execute("INSERT INTO backup_runs (tenant_id, status, slot_used, size_bytes, sha256_checksum, verified, "
                 "schema_version, row_counts) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)",
                 (tenant_id, status, slot, int(size), sha, verified, version, json.dumps(counts or {})))


def mark_verified(conn, tenant_id):
    conn.execute("UPDATE backup_runs SET verified = TRUE WHERE id = (SELECT max(id) FROM backup_runs "
                 "WHERE tenant_id = %s AND status = 'OK')", (tenant_id,))
