"""Dashboard command worker (DS2, SD2). One job: claim queued dashboard commands and run them once.

Claim = short DB session (FOR UPDATE SKIP LOCKED); the handler runs with no session open; the result is
saved in a second short session. A command that crashes is marked FAILED, never retried blindly: the
owner clicks again and a fresh action_uuid is issued (a double SEND must be impossible).
"""
import os
import sys
from datetime import datetime, timezone

from core.logger import fail, get_logger
from db.connection import connect
from engine.session import session
from engine import ai_reply_gate
from ops import command_handlers

log = get_logger("ops.dashboard_commands")
BATCH = 20
_CLAIM = ("UPDATE dashboard_commands SET status = 'RUNNING' WHERE id IN (SELECT id FROM dashboard_commands "
          "WHERE tenant_id = %s AND status = 'PENDING' ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED) "
          "RETURNING id, command, payload_json")
_DONE = "UPDATE dashboard_commands SET status = %s, result = %s, finished_at_utc = %s WHERE id = %s"


def run(connect_fn, tenant_id="agency_self", env=None, now_fn=None, handler=command_handlers.run_one):
    """Returns {'done': n, 'failed': n}. Result codes only; payloads are never logged."""
    now_fn = now_fn or (lambda: datetime.now(timezone.utc))
    with session(connect_fn, tenant_id) as conn:
        ai_reply_gate.release_due(conn, tenant_id, now_fn())           # PR #39: queued AI replies whose undo window is over
    with session(connect_fn, tenant_id) as conn:
        jobs = conn.execute(_CLAIM, (tenant_id, BATCH)).fetchall()
    counts = {"done": 0, "failed": 0}
    for cid, command, payload in jobs:
        try:
            status, result = "DONE", str(handler(command, tenant_id, payload, env, connect_fn))[:200]
        except Exception as exc:
            status, result = "FAILED", type(exc).__name__
        counts["done" if status == "DONE" else "failed"] += 1
        with session(connect_fn, tenant_id) as conn:
            conn.execute(_DONE, (status, result, now_fn(), cid))
    return counts


def main(env=None, connect_fn=connect):
    env = os.environ if env is None else env
    try:
        out = run(connect_fn, env.get("TENANT_ID", "agency_self"), env)
    except Exception as exc:
        fail("ops.dashboard_commands", exc)
        return 1
    log.info("dashboard commands done", **out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
