"""Idempotent migration runner. One job: apply db/migrations/*.sql in order, each file once.

Applied files are recorded in schema_migrations and skipped next time. That fixes the old failure where
re-running 005-008 against a live database tripped their narrower CHECK constraints on newer data rows
(dashboard_commands). A database that already has the schema but no record yet is baselined: every file up
to BASELINE_THROUGH is marked applied without running it (they were applied by earlier runs / the SQL editor).
Files are still written to be re-runnable; run(..., replay=True) re-applies them all (used by the tests).
Each file runs in its own transaction under an advisory lock so two runners cannot collide.

Usage:  python -m db.migrate
"""
import sys
from pathlib import Path

from core.logger import fail, get_logger
from db.connection import apply_timeouts, connect

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
LOCK_ID = 7_345_001  # arbitrary constant: "lead-sending-engine migrations"

BASELINE_THROUGH = "011_verified_placement.sql"

log = get_logger("db.migrate")


def ensure_table(conn):
    """Create schema_migrations; on a live database that predates it, baseline the already-applied files."""
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY, "
                 "applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
    empty = conn.execute("SELECT count(*) FROM schema_migrations").fetchone()[0] == 0
    legacy = conn.execute("SELECT to_regclass('sender_accounts') IS NOT NULL").fetchone()[0]
    if empty and legacy:
        for path in list_migrations():
            if path.name <= BASELINE_THROUGH:
                mark(conn, path.name)


def mark(conn, name):
    conn.execute("INSERT INTO schema_migrations (name) VALUES (%s) ON CONFLICT DO NOTHING", (name,))


def list_migrations(directory=MIGRATIONS_DIR):
    return sorted(Path(directory).glob("*.sql"))


def apply_migration(conn, path):
    """Run one migration file atomically (all of it, or none of it)."""
    sql = Path(path).read_text(encoding="utf-8")
    with conn.transaction():
        apply_timeouts(conn)
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_ID,))
        conn.execute(sql)  # no params -> multi-statement script, no % handling


def run(conn, directory=MIGRATIONS_DIR, replay=False):
    """Apply every migration not yet recorded, in order; returns the file names applied now."""
    ensure_table(conn)
    done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
    applied = []
    for path in list_migrations(directory):
        if path.name in done and not replay:
            continue
        apply_migration(conn, path)
        mark(conn, path.name)
        log.info("migration applied", file=path.name)
        applied.append(path.name)
    return applied


def main():
    try:
        with connect() as conn:
            applied = run(conn)
    except Exception as exc:  # report a masked 3-field diagnostic, no traceback dump
        fail("db.migrate", exc)
        return 1
    log.info("migrations done", count=len(applied))
    return 0


if __name__ == "__main__":
    sys.exit(main())
