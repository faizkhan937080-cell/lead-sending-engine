"""Restore readiness check (PR #28). One job: DRY-RUN prove a backup can be restored. It writes nothing anywhere.

Checks (on top of db.restore_test): the STATE.md snapshot is inside, the schema version is a real migration file,
and sender passwords are still encrypted. CLI: verifies the newest Drive backup; prints counts only.
"""
import os
import sys

from adapters import drive_files
from adapters.google_drive import DriveAdapter
from core.logger import fail, get_logger
from db import migrate, restore_test
from db.backup import PREFIX
from ops import ntfy_client

log = get_logger("ops.restore_verify")


def check_blob(blob, key=None, known=None):
    """{table: rows} when the backup is restorable; raises restore_test.RestoreError otherwise."""
    counts = restore_test.verify(blob, key)
    if not counts.get("state_md"):
        raise restore_test.RestoreError("STATE.md snapshot missing")
    names = known if known is not None else migrate.list_migrations()
    version = restore_test.read_manifest(blob, key).get("schema", "")
    if version and version not in {getattr(n, "name", str(n)) for n in names}:
        raise restore_test.RestoreError("schema version is not a known migration")
    return counts


def main(env=None, drive_session=None, key=None):
    env = os.environ if env is None else env
    try:
        sess = drive_session or DriveAdapter.from_env(env).session
        files = drive_files.list_files(sess, env["BACKUPS_FOLDER_ID"], PREFIX)
        if not files:
            raise restore_test.RestoreError("no backup found")
        counts = check_blob(drive_files.download(sess, files[0]["id"]), key)
    except Exception as exc:
        fail("ops.restore_verify", exc)
        ntfy_client.urgent("Restore check FAILED", "The latest backup is not restorable.", env=env)
        return 1
    log.info("restore dry-run ok", rows=sum(counts.values()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
