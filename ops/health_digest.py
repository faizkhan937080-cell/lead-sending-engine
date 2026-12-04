"""Daily heartbeat / dead-man's switch (R5, B8). One job: one zero-PII status push at 21:00 IST.

If the owner's phone does NOT get this push around 9 PM, something is down. Only counts and
yes/no flags are sent. Schedule: .github/workflows/health_digest.yml (15:30 UTC = 21:00 IST).
"""
import os
import sys

from core.logger import fail, get_logger
from db.connection import connect
from engine.session import session
from ops import ntfy_client, risk_sentinel
from safety.kill_switch import is_global_send_enabled

log = get_logger("ops.health_digest")


def build_digest(conn):
    sent, bounced = conn.execute(
        "SELECT count(*) FILTER (WHERE status = 'SENT'), count(*) FILTER (WHERE status = 'BOUNCED') "
        "FROM outreach_messages WHERE counted_utc_date = (now() AT TIME ZONE 'utc')::date").fetchone()
    active, paused = conn.execute(
        "SELECT count(*) FILTER (WHERE status = 'ACTIVE'), "
        "count(*) FILTER (WHERE status IN ('AUTH_PAUSED', 'THROTTLE_COOLDOWN')) FROM sender_accounts"
    ).fetchone()
    copy_errors = conn.execute("SELECT count(*) FROM outreach_messages WHERE status = 'COPY_ERROR' "
                               "AND locked_at_utc IS NULL").fetchone()[0]
    return {"sent_today": sent, "bounced_today": bounced, "senders_active": active,
            "senders_paused": paused, "copy_errors": copy_errors,
            "sending_on": is_global_send_enabled(conn)}


def digest_text(d):
    state = "ON" if d["sending_on"] else "OFF"
    return (f"Alive. Sending {state}. Sent {d['sent_today']}, bounced {d['bounced_today']}, "
            f"senders active {d['senders_active']}, paused {d['senders_paused']}, "
            f"copy errors {d['copy_errors']}.")


def main(env=None, connect_fn=connect, notifier=ntfy_client.notify):
    env = os.environ if env is None else env
    try:
        with session(connect_fn, env.get("TENANT_ID", "agency_self")) as conn:
            digest = build_digest(conn)
        pushed = notifier("Daily heartbeat", digest_text(digest), env=env)
    except Exception as exc:
        fail("ops.health_digest", exc)
        ntfy_client.urgent("Heartbeat failed", "Daily health digest could not run.", env=env)
        return 1
    risk_sentinel.main([], env, connect_fn)                      # PR #42: daily risk sweep (never fails the digest)
    log.info("heartbeat", pushed=pushed, **{k: v for k, v in digest.items() if isinstance(v, int)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
