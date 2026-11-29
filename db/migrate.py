"""Idempotent migration runner. One job: apply db/migrations/*.sql in order.

Every migration is written to be re-runnable (IF NOT EXISTS, DROP POLICY IF
EXISTS, ON CONFLICT DO NOTHING), so running this twice gives 0 errors. Each file
runs in its own transaction under an advisory lock so two runners cannot collide.

Usage:  python -m db.migrate
"""
import sys
from pathlib import Path

from core.logger import fail, get_logger
from db.connection import apply_timeouts, connect

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
LOCK_ID = 7_345_001  # arbitrary constant: "lead-sending-engine migrations"

log = get_logger("db.migrate")


def list_migrations(directory=MIGRATIONS_DIR):
    return sorted(Path(directory).glob("*.sql"))


def apply_migration(conn, path):
    """Run one migration file atomically (all of it, or none of it)."""
    sql = Path(path).read_text(encoding="utf-8")
    with conn.transaction():
        apply_timeouts(conn)
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_ID,))
        conn.execute(sql)  # no params -> multi-statement script, no % handling


def run(conn, directory=MIGRATIONS_DIR):
    """Apply every migration in order; returns the applied file names."""
    applied = []
    for path in list_migrations(directory):
        apply_migration(conn, path)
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
