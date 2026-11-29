"""PR #5: the dashboard command queue (migration 005) and its worker (ops/dashboard_commands.py)."""
import uuid

import pytest
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb

from ops import command_handlers, dashboard_commands
from tests.helpers import Tracker, add_lead

INSERT = ("INSERT INTO dashboard_commands (command, action_uuid, payload_json, actor_email) "
          "VALUES (%s, %s, %s, 'owner@example.com')")


def queue(pg, command="SYNC_NOW", payload=None, key=None):
    pg.execute(INSERT, (command, key or uuid.uuid4(), Jsonb(payload or {})))


def test_one_action_uuid_is_one_command(pg):
    key = uuid.uuid4()
    queue(pg, key=key)
    with pytest.raises(UniqueViolation):
        queue(pg, key=key)


def test_worker_runs_each_command_once_and_stores_a_code(pg):
    seen = []
    queue(pg, "SYNC_NOW"), queue(pg, "REVERSE_DNC")
    handler = lambda cmd, tenant, payload, env, cf: (seen.append(cmd), "ok")[1]
    assert dashboard_commands.run(Tracker(pg), handler=handler) == {"done": 2, "failed": 0}
    assert dashboard_commands.run(Tracker(pg), handler=handler) == {"done": 0, "failed": 0}
    assert seen == ["SYNC_NOW", "REVERSE_DNC"]
    assert {r[0] for r in pg.execute("SELECT status FROM dashboard_commands").fetchall()} == {"DONE"}


def test_a_crashing_command_is_failed_not_retried_and_leaks_no_message(pg):
    queue(pg)

    def boom(*a):
        raise RuntimeError("secret detail p1@co.example")
    assert dashboard_commands.run(Tracker(pg), handler=boom) == {"done": 0, "failed": 1}
    status, result = pg.execute("SELECT status, result FROM dashboard_commands").fetchone()
    assert (status, result) == ("FAILED", "RuntimeError")
    assert dashboard_commands.run(Tracker(pg), handler=boom) == {"done": 0, "failed": 0}


def test_erase_handler_forgets_the_lead_by_id(pg):
    lid = add_lead(pg, "gone@co1.example")
    assert command_handlers.run_one("ERASE_LEAD", "agency_self", {"lead_id": lid}, {}, Tracker(pg)) == "ERASED"
    assert pg.execute("SELECT count(*) FROM leads").fetchone()[0] == 0
    assert command_handlers.run_one("ERASE_LEAD", "agency_self", {"lead_id": lid}, {}, Tracker(pg)) == "NOT_FOUND"


def test_main_returns_one_when_the_database_is_down():
    def down():
        raise RuntimeError("down")
    assert dashboard_commands.main({}, connect_fn=down) == 1
