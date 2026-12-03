"""Monthly restore check (B8). One job: prove the newest backup can really be opened and is complete.

Downloads the latest Drive backup, decrypts it with FERNET_MASTER_KEY, un-gzips it and checks: manifest present,
every table's row count matches, the sha256 matches, required key columns exist, and every sender credential is
still encrypted. It does NOT load the data into a database (integrity check only). Failure -> urgent ntfy.
"""
import gzip
import hashlib
import json
import os
import sys

from adapters import drive_files
from adapters.google_drive import DriveAdapter
from core.logger import fail, get_logger
from db.backup import PREFIX, TABLES
from db.vault import _fernet
from ops import ntfy_client

REQUIRED = {"leads": "email_lower", "outreach_messages": "message_id_header", "approval_queue": "action_uuid",
            "sender_accounts": "email", "suppression_list": "scope"}
log = get_logger("db.restore_test")


class RestoreError(RuntimeError):
    pass


def read_manifest(blob, key=None):
    """The manifest line of a backup (decrypts, never loads rows anywhere)."""
    lines = [x for x in gzip.decompress(_fernet(key).decrypt(blob)).split(b"\n") if x]
    return json.loads(lines[-1])


def verify(blob, key=None):
    """Raises RestoreError when anything is wrong; returns {table: rows} when the backup is sound."""
    try:
        lines = gzip.decompress(_fernet(key).decrypt(blob)).split(b"\n")
    except Exception as exc:
        raise RestoreError("cannot decrypt or unzip") from exc
    lines = [x for x in lines if x]
    manifest = json.loads(lines[-1]) if lines else {}
    if not manifest.get("manifest"):
        raise RestoreError("manifest missing")
    counts, digest, seen_cols = {t: 0 for t in TABLES}, hashlib.sha256(), {}
    for line in lines[:-1]:
        digest.update(line + b"\n")
        item = json.loads(line)
        counts[item["t"]] = counts.get(item["t"], 0) + 1
        seen_cols.setdefault(item["t"], set(item["r"]))
        token = item["r"].get("sender_credentials_enc")
        if token and not str(token).startswith("gAAAA"):
            raise RestoreError("plain credential found in backup")
    if {k: v for k, v in counts.items() if v} != {k: v for k, v in manifest["counts"].items() if v} or digest.hexdigest() != manifest["sha256"]:
        raise RestoreError("row counts or checksum do not match the manifest")
    for table, col in REQUIRED.items():
        if counts.get(table) and col not in seen_cols[table]:
            raise RestoreError(f"{table} lost column {col}")
    return counts


def main(env=None, drive_session=None, key=None):
    env = os.environ if env is None else env
    try:
        sess = drive_session or DriveAdapter.from_env(env).session
        files = drive_files.list_files(sess, env["BACKUPS_FOLDER_ID"], PREFIX)
        if not files:
            raise RestoreError("no backup found")
        counts = verify(drive_files.download(sess, files[0]["id"]), key)
    except Exception as exc:
        fail("db.restore_test", exc)
        ntfy_client.urgent("Restore test FAILED", "The latest backup could not be verified.", env=env)
        return 1
    ntfy_client.notify("Restore test passed", f"Latest backup verified, {sum(counts.values())} rows.", env=env)
    log.info("restore test passed", rows=sum(counts.values()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
