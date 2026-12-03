"""PR #28: backup run log, slot rotation, STATE.md snapshot and the restore dry-run."""
import gzip
import json

import pytest

from adapters import drive_files
from db import restore_test, vault
from tests.inbox_kit import one
from tests.test_backup import KEY, FakeDrive, do_backup, populate


def test_pr28_run_is_logged_with_slot_size_checksum_and_state_snapshot(pg):
    populate(pg)
    drive = FakeDrive()
    drive_files.upload(drive, "FOLDER1", "lse-backup-slot-1", b"x")
    out, drive, _ = do_backup(pg, drive)
    row = pg.execute("SELECT status, slot_used, size_bytes, sha256_checksum, verified FROM backup_runs").fetchone()
    assert drive.files[out["file_id"]][0] == "lse-backup-slot-1" and len(drive.files) == 1
    assert row[0] == "OK" and row[1] == "lse-backup-slot-1" and row[2] > 0 and len(row[3]) == 64 and row[4] is False
    lines = gzip.decompress(vault._fernet(KEY).decrypt(out["blob"])).decode().splitlines()
    assert json.loads(lines[0])["t"] == "state_md"
    from db import backup_meta
    backup_meta.mark_verified(pg, "agency_self")
    assert one(pg, "SELECT verified FROM backup_runs") is True


def test_pr28_restore_dry_run_accepts_a_good_backup_and_needs_the_state_snapshot(pg):
    from ops import restore_verify
    populate(pg)
    out, drive, _ = do_backup(pg)
    assert restore_verify.check_blob(out["blob"], KEY)["leads"] == 2
    assert restore_verify.main({"BACKUPS_FOLDER_ID": "FOLDER1"}, drive_session=drive, key=KEY) == 0
    bad = vault._fernet(KEY).encrypt(gzip.compress(json.dumps({"manifest": True, "counts": {}, "sha256": hashlib_empty()}).encode() + b"\n"))
    with pytest.raises(restore_test.RestoreError):
        restore_verify.check_blob(bad, KEY)


def hashlib_empty():
    import hashlib
    return hashlib.sha256().hexdigest()
