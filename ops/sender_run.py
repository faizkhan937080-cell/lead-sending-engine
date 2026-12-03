"""Sender runner (L7, R1, M3, SD7). One job: one scheduled pass over every ACTIVE mailbox in ONE 25-minute budget.

engine.sender.run_sender mails one mailbox. This runner calls it once per ACTIVE mailbox, one after the
other, and shares the R1 budget so the whole job leaves before the next 30-minute run starts.
DRY_RUN, GLOBAL_SEND_ENABLED, the kill-switch, L1-L9 and the M3 send windows are all enforced inside
run_sender and the safety guard; this file never reads or changes a flag.
"""
import os
import time
from collections import Counter

from analytics import ml_capture
from core.logger import fail, get_logger
from db.connection import connect
from engine import sender
from engine.session import session

log = get_logger("ops.sender_run")


def shared_clock(t0, mono=time.monotonic):
    """run_sender reads its start time first. Report 0 then, and the shared elapsed time afterwards."""
    first = []

    def clock():
        if not first:
            first.append(1)
            return 0.0
        return mono() - t0
    return clock


def active_ids(connect_fn, tenant_id):
    with session(connect_fn, tenant_id) as conn:
        return [r[0] for r in conn.execute(
            "SELECT id FROM sender_accounts WHERE tenant_id = %s AND status = 'ACTIVE' ORDER BY id",
            (tenant_id,)).fetchall()]


def run(connect_fn, tenant_id="agency_self", *, key=None, env=None, mono=time.monotonic, run_one=sender.run_sender,
        **kwargs):
    t0, totals = mono(), Counter()
    for sender_id in active_ids(connect_fn, tenant_id):
        if mono() - t0 >= sender.MAX_RUN_SECONDS:
            totals["stopped_budget"] += 1
            break
        out = run_one(connect_fn, sender_id, tenant_id, key=key, env=env, clock=shared_clock(t0, mono), **kwargs)
        totals["mailboxes"] += 1
        totals.update({k: v for k, v in out.items() if isinstance(v, int)})
    return dict(totals)


def main(env=None, connect_fn=connect):
    env = os.environ if env is None else env
    try:
        totals = run(connect_fn, env.get("TENANT_ID", "agency_self"), key=env.get("FERNET_MASTER_KEY"), env=env)
    except Exception as exc:
        fail("ops.sender_run", exc)
        return 1
    ml_capture.safe_sweep(connect_fn, env.get("TENANT_ID", "agency_self"), env)
    log.info("sender run done", **totals)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
