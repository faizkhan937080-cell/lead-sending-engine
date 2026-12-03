"""PR #18: SET_SENDER (ops/sender_command.py, migration 008) and the Drive slot / 403 reason helpers."""
import json
import uuid

import pytest
from psycopg.types.json import Jsonb

from adapters import drive_files
from ops import command_handlers
from tests.helpers import Tracker, add_sender


def run(pg, payload):
    return command_handlers.run_one("SET_SENDER", "agency_self", payload, {}, Tracker(pg))


def row(pg, sid):
    return pg.execute("SELECT status, daily_limit FROM sender_accounts WHERE id = %s", (sid,)).fetchone()


def test_migration_008_allows_the_command(pg):
    pg.execute("INSERT INTO dashboard_commands (command, action_uuid, payload_json, actor_email) "
               "VALUES ('SET_SENDER', %s, %s, 'o@example.com')", (uuid.uuid4(), Jsonb({})))


def test_status_and_cap_change_is_audited_old_to_new(pg):
    sid = add_sender(pg, "s1@gmail.example", status="INCUBATION", daily_limit=0)
    assert run(pg, {"sender_id": sid, "status": "ACTIVE", "cap": 5, "actor": "owner@example.com"}) == "SENDER_UPDATED"
    assert row(pg, sid) == ("ACTIVE", 5)
    actor, action, target, meta = pg.execute("SELECT actor_email, action, target_id, metadata_json FROM admin_audit_log "
                                             "WHERE action = 'SET_SENDER'").fetchone()
    assert (actor, action, target) == ("owner@example.com", "SET_SENDER", str(sid))
    assert (meta["from_status"], meta["to_status"], meta["from_cap"], meta["to_cap"]) == ("INCUBATION", "ACTIVE", 0, 5)
    assert "timestamp_utc" in meta and "s1@gmail" not in json.dumps(meta)


@pytest.mark.parametrize("asked", [16, 50, 9999])
def test_sd3_cap_is_clamped_to_the_free_gmail_ceiling_in_the_worker(pg, asked):
    sid = add_sender(pg, "s1@gmail.example", status="WARMUP", daily_limit=0)
    assert run(pg, {"sender_id": sid, "cap": asked}) == "SENDER_UPDATED_CAPPED"
    assert row(pg, sid) == ("WARMUP", 15)


def test_cap_only_and_status_only_keep_the_other_value(pg):
    sid = add_sender(pg, "s1@gmail.example", status="ACTIVE", daily_limit=10)
    assert run(pg, {"sender_id": sid, "cap": 4}) == "SENDER_UPDATED" and row(pg, sid) == ("ACTIVE", 4)
    assert run(pg, {"sender_id": sid, "status": "STANDBY"}) == "SENDER_UPDATED" and row(pg, sid) == ("STANDBY", 4)
    assert run(pg, {"sender_id": sid, "status": "STANDBY", "cap": 4}) == "NO_CHANGE"


@pytest.mark.parametrize("status", ["AUTH_PAUSED", "THROTTLE_COOLDOWN"])
def test_engine_owned_statuses_are_never_overwritten(pg, status):
    sid = add_sender(pg, "s1@gmail.example", status=status, daily_limit=3)
    assert run(pg, {"sender_id": sid, "status": "ACTIVE", "cap": 5}) == "ENGINE_OWNED"
    assert row(pg, sid) == (status, 3)


@pytest.mark.parametrize("payload,code", [({"sender_id": 1, "status": "PAUSED"}, "BAD_STATUS"),
                                          ({"sender_id": 1, "status": "AUTH_PAUSED"}, "BAD_STATUS"),
                                          ({"sender_id": 1, "cap": -1}, "BAD_CAP"), ({"sender_id": 1, "cap": "x"}, "BAD_CAP"),
                                          ({"sender_id": 1}, "NO_CHANGE"), ({"status": "ACTIVE"}, "NOT_FOUND"),
                                          ({"sender_id": 999999, "status": "ACTIVE"}, "NOT_FOUND")])
def test_bad_input_is_refused_with_a_code(pg, payload, code):
    assert run(pg, payload) == code
    assert pg.execute("SELECT count(*) FROM admin_audit_log WHERE action = 'SET_SENDER'").fetchone()[0] == 0


def test_the_command_never_touches_the_send_switches(pg):
    before = pg.execute("SELECT key, value FROM system_config ORDER BY key").fetchall()
    sid = add_sender(pg, "s1@gmail.example", status="INCUBATION")
    run(pg, {"sender_id": sid, "status": "ACTIVE", "cap": 5})
    assert pg.execute("SELECT key, value FROM system_config ORDER BY key").fetchall() == before


class Reply:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body or {}

    def json(self):
        return self._body


class SlotDrive:
    def __init__(self, files, post_status=200, quota=False):
        self.files, self.patches, self.posts, self.post_status, self.quota = files, [], 0, post_status, quota

    def get(self, url, params=None, timeout=None):
        return Reply(200, {"files": self.files})

    def patch(self, url, params=None, data=None, headers=None, timeout=None):
        self.patches.append(url.rsplit("/", 1)[-1])
        return Reply(200)

    def post(self, url, params=None, data=None, headers=None, timeout=None):
        self.posts += 1
        body = {"error": {"errors": [{"reason": "storageQuotaExceeded", "message": "p1@co.example"}]}}
        return Reply(self.post_status, body if self.quota else {"id": "new1"})


def test_with_owner_made_slot_files_the_oldest_one_is_overwritten_and_nothing_is_created():
    drive = SlotDrive([{"id": "a", "name": "lse-backup-slot-1"}, {"id": "b", "name": "lse-backup-slot-2"},
                       {"id": "c", "name": "other.txt"}])
    assert drive_files.store(drive, "F", "lse-backup-x", b"data") == "b"
    assert drive.patches == ["b"] and drive.posts == 0


def test_without_slot_files_a_new_file_is_created():
    drive = SlotDrive([])
    assert drive_files.store(drive, "F", "lse-backup-x", b"data") == "new1" and drive.posts == 1


def test_a_403_logs_only_the_sanitised_google_reason():
    drive = SlotDrive([], post_status=403, quota=True)
    with pytest.raises(RuntimeError) as err:
        drive_files.store(drive, "F", "lse-backup-x", b"data")
    assert str(err.value) == "drive upload http 403 reason storageQuotaExceeded"
    assert "co.example" not in str(err.value)
