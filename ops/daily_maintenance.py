"""Daily maintenance runner (X11, X3, X19). One job: the lead housekeeping nobody else schedules.

1. engine.sticky_hold.run: follow-ups whose mailbox is down wait 5 days (PAUSED_SENDER_HOLD), then a
   30-day SENDER_ABORTED_COOLDOWN, then restart as a fresh Email 1.
2. sync.reverify.run_reverify: flag old NEW leads, expire old STALE leads and re-verify only tomorrow's
   stale leads (X19). Without REVERIFY_API_KEY this part is skipped and the run still succeeds.
"""
import os
from datetime import datetime, timezone

from adapters.reverify_client import make_verifier
from core.logger import fail, get_logger
from db.connection import connect
from engine import sticky_hold
from engine.session import session
from sync import reverify

log = get_logger("ops.daily_maintenance")


def run(connect_fn, tenant_id="agency_self", *, env=None, now=None, verifier=None, resolver=None):
    env = os.environ if env is None else env
    now = now or datetime.now(timezone.utc)
    with session(connect_fn, tenant_id) as conn:
        out = {"sticky": sticky_hold.run(conn, now)}
    try:
        out["reverify"] = reverify.run_reverify(connect_fn, tenant_id, verifier or make_verifier(env, resolver),
                                                env, resolver=resolver, now=now)
    except reverify.ReverifyConfigError:
        out["reverify"] = "skipped_no_key"
    return out


def main(env=None, connect_fn=connect):
    env = os.environ if env is None else env
    try:
        out = run(connect_fn, env.get("TENANT_ID", "agency_self"), env=env)
    except Exception as exc:
        fail("ops.daily_maintenance", exc)
        return 1
    log.info("daily maintenance done", **out["sticky"], reverify=str(out["reverify"])[:80])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
