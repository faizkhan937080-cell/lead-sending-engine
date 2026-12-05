"""Tick lease (PR #45). One job: let only one recovery/warm-up tick run at a time, safely on the Neon pooler.

Neon's -pooler is PgBouncer in transaction mode, so a session advisory lock held for the whole run (the PR #42
design) is not kept and the final COMMIT failed with "received 2 results from command 'COMMIT'" (Deviation S6).
A lease is a row in system_config (key + UTC expiry) taken and freed in two SHORT transactions; no connection
stays open while the tick runs. A crashed tick frees itself when the expiry passes.
"""
from datetime import datetime, timedelta, timezone

from core.logger import get_logger

log = get_logger("ops.tick_lease")
LEASE_MINUTES = 36                      # workflow timeout is 35 min: a dead tick never blocks longer than that
_TAKE = ("INSERT INTO system_config (key, value) VALUES (%s, %s) "
         "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now() "
         "WHERE system_config.value::timestamptz < %s RETURNING key")


def _stamp(moment):
    return moment.astimezone(timezone.utc).isoformat()


def take(connect_fn, name, now=None):
    """True when this run now owns the lease; False when another tick holds an unexpired one."""
    now = now or datetime.now(timezone.utc)
    with connect_fn() as conn:
        row = conn.execute(_TAKE, (name, _stamp(now + timedelta(minutes=LEASE_MINUTES)), _stamp(now))).fetchone()
    return row is not None


def release(connect_fn, name, now=None):
    """Free the lease (best effort: a failure here only means the expiry frees it later)."""
    now = now or datetime.now(timezone.utc)
    try:
        with connect_fn() as conn:
            conn.execute("UPDATE system_config SET value = %s, updated_at = now() WHERE key = %s",
                         (_stamp(now - timedelta(minutes=1)), name))
    except Exception as exc:                                    # noqa: BLE001 - never fail a finished tick
        log.warning("lease release failed; it expires by itself", error=type(exc).__name__)
