import gzip
import json
from datetime import timedelta

import pytest

from adapters import drive_files
from db import backup, restore_test, vault
from tests.helpers import Tracker, add_lead, add_sender
from tests.inbox_kit import NOW, one, sent

KEY = vault.generate_key()


class FakeDrive:
    """AuthorizedSession stand-in: POST = upload, PATCH = overwrite, GET list / media."""
    def __init__(self, fail_upload=False):
        self.files, self.fail, self.posts = {}, fail_upload, []

    def post(self, url, params=None, data=None, headers=None, timeout=None):
        self.posts.append((url, params, headers, timeout))
        if self.fail:
            return type("R", (), {"status_code": 500, "json": lambda s: {}})()
        fid = f"f{len(self.files) + 1}"
        name = json.loads(data.split(b"\r\n\r\n")[1].split(b"\r\n--")[0])["name"]
        self.files[fid] = (name, data.split(b"\r\n\r\n", 2)[2].rsplit(b"\r\n--", 1)[0])
        return type("R", (), {"status_code": 200, "json": lambda s, f=fid: {"id": f}})()

    def patch(self, url, params=None, data=None, headers=None, timeout=None):
        fid = url.rsplit("/", 1)[-1]
        self.files[fid] = (self.files[fid][0], data)
        return type("R", (), {"status_code": 200})()

    def get(self, url, params=None, timeout=None):
        if params and params.get("alt") == "media":
            blob = self.files[url.rsplit("/", 1)[-1]][1]
            return type("R", (), {"status_code": 200, "content": blob})()
        items = [{"id": k, "name": v[0], "size": len(v[1])} for k, v in reversed(list(self.files.items()))]
        return type("R", (), {"status_code": 200, "json": lambda s: {"files": items}})()


def populate(pg, old_days=100):
    sid = add_sender(pg, "faiz@gmail.example", key=KEY, daily_limit=15)
    lid = add_lead(pg, "p1@co1.example", status="CONTACTED")
    sent(pg, sid, lid, 1, "<old@gmail.example>", "Old", at=NOW - timedelta(days=old_days))
    lid2 = add_lead(pg, "p2@co2.example", status="CONTACTED")
    sent(pg, sid, lid2, 1, "<new@gmail.example>", "New", at=NOW - timedelta(days=2))
    pg.execute("INSERT INTO approval_queue (lead_id, intent_class, status, reply_full_text, created_at) "
               "VALUES (%s, 'POSITIVE', 'SENT', 'old text', %s)", (lid, NOW - timedelta(days=95)))
    return sid


def do_backup(pg, drive=None, **kw):
    drive = drive or FakeDrive()
    notes = []
    out = backup.run(Tracker(pg), "agency_self", "FOLDER1", drive, NOW, notifier=lambda t, m, env=None: notes.append(m),
                     key=KEY, **kw)
    return out, drive, notes


def test_x20_backup_is_encrypted_gzip_jsonl_with_a_manifest_and_encrypted_credentials(pg):
    populate(pg)
    out, drive, _ = do_backup(pg)
    name, blob = drive.files[out["file_id"]]
    assert name == "lse-backup-20260310-1500.jsonl.gz.enc" and blob.startswith(b"gAAAA")
    lines = gzip.decompress(vault._fernet(KEY).decrypt(blob)).decode().splitlines()
    manifest = json.loads(lines[-1])
    assert manifest["manifest"] and manifest["counts"]["leads"] == 2 and manifest["counts"]["outreach_messages"] == 2
    assert '"sender_credentials_enc": "gAAAA' in "".join(lines) and manifest["schema"] and "state_md" in manifest["counts"]
    assert out["rows"] == sum(manifest["counts"].values())


def test_x20_bodies_older_than_90_days_are_cleared_only_after_the_upload(pg):
    populate(pg)
    out, drive, _ = do_backup(pg)
    bodies = dict(pg.execute("SELECT message_id_header, body_text IS NULL FROM outreach_messages").fetchall())
    assert bodies == {"<old@gmail.example>": True, "<new@gmail.example>": False}
    assert one(pg, "SELECT reply_full_text IS NULL FROM approval_queue") is True and out["cleared"] == 2
    _, blob = drive.files[out["file_id"]]
    assert blob.startswith(b"gAAAA")                                      # sanity: it is a Fernet token (random bytes can contain "old" by chance)
    assert restore_test.verify(blob, KEY)["leads"] == 2
    rows = gzip.decompress(vault._fernet(KEY).decrypt(blob)).decode()
    assert '"body_text": "body"' in rows and rows.count('"body_text": "body"') == 2    # bodies live on in the backup


def test_x20_a_failed_upload_leaves_every_body_in_place(pg):
    populate(pg)
    with pytest.raises(RuntimeError):
        do_backup(pg, FakeDrive(fail_upload=True))
    assert one(pg, "SELECT count(*) FROM outreach_messages WHERE body_text IS NOT NULL") == 2


def test_x20_alert_fires_at_750mb_and_not_below(pg, monkeypatch):
    assert backup.SIZE_ALERT_BYTES == 750 * 1024 * 1024
    populate(pg)
    assert do_backup(pg)[2] == []
    monkeypatch.setattr(backup, "SIZE_ALERT_BYTES", 1)
    notes = do_backup(pg)[2]
    assert len(notes) == 1 and "MB" in notes[0] and "@" not in notes[0]


def test_x20_inbox_bookkeeping_older_than_120_days_is_pruned(pg):
    sid = populate(pg)
    for age in (10, 130):
        pg.execute("INSERT INTO inbox_seen (sender_id, msg_key, outcome, seen_at_utc) VALUES (%s, %s, 'X', %s)",
                   (sid, f"k{age}", NOW - timedelta(days=age)))
    do_backup(pg)
    assert one(pg, "SELECT count(*) FROM inbox_seen") == 1


def test_b8_restore_test_passes_on_a_good_backup_and_reports_row_counts(pg):
    populate(pg)
    _, drive, _ = do_backup(pg)
    assert restore_test.main({"BACKUPS_FOLDER_ID": "FOLDER1"}, drive_session=drive, key=KEY) == 0


def test_b8_restore_test_detects_tampering_wrong_key_and_missing_backup(pg):
    populate(pg)
    out, drive, _ = do_backup(pg)
    name, blob = drive.files[out["file_id"]]
    with pytest.raises(restore_test.RestoreError):
        restore_test.verify(blob[:-5] + b"AAAAA", KEY)
    with pytest.raises(restore_test.RestoreError):
        restore_test.verify(blob, vault.generate_key())
    assert restore_test.main({"BACKUPS_FOLDER_ID": "F"}, drive_session=FakeDrive(), key=KEY) == 1


def test_b8_restore_test_rejects_a_backup_whose_counts_do_not_match(pg):
    lines = [json.dumps({"t": "leads", "r": {"email_lower": "a"}}).encode(),
             json.dumps({"manifest": True, "counts": {t: 0 for t in backup.TABLES}, "sha256": "x"}).encode()]
    with pytest.raises(restore_test.RestoreError):
        restore_test.verify(vault._fernet(KEY).encrypt(gzip.compress(b"\n".join(lines) + b"\n")), KEY)


def test_b8_a_plain_credential_inside_a_backup_is_a_failure(pg):
    row = json.dumps({"t": "sender_accounts", "r": {"email": "a", "sender_credentials_enc": "plain-password"}}).encode()
    manifest = json.dumps({"manifest": True, "counts": {"sender_accounts": 1}, "sha256": "x"}).encode()
    with pytest.raises(restore_test.RestoreError, match="plain credential"):
        restore_test.verify(vault._fernet(KEY).encrypt(gzip.compress(row + b"\n" + manifest + b"\n")), KEY)


def test_drive_upload_uses_multipart_into_the_folder_with_a_long_timeout():
    drive = FakeDrive()
    fid = drive_files.upload(drive, "FOLDER9", "x.bin", b"\x00\x01payload")
    _, params, headers, timeout = drive.posts[0]
    assert params["uploadType"] == "multipart" and headers["Content-Type"].startswith("multipart/related")
    assert timeout == drive_files.BODY_TIMEOUT_S and drive.files[fid][1] == b"\x00\x01payload"
    assert drive_files.list_files(drive, "FOLDER9", "x")[0]["name"] == "x.bin"

