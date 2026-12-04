"""Runtime risk sentinel (PR #42). One job: find live anomalies, store them in system_risk_alerts, push NEW criticals.

Runs at the end of rollup_mirror and health_digest, and on its own workflow. Detectors (counts and minutes only):
  CRON_STALL       recovery_warmup or rollup heartbeat older than 70 minutes
  QUEUE_STUCK      warm-up replies overdue more than 90 minutes; SENDING_LOCKED rows older than 45 minutes (X15)
  AUTH_SPIKE       any AUTH_PAUSED mailbox; 2+ AUTO_PAUSE events in 6 hours (1 = WARN)
  TELEMETRY_DRIFT  Lead Sending Mirror export older than 180 minutes
A detector that stops firing is resolved automatically. `smoke-fail <code>` / `smoke-ok` record the post-deploy check.
"""
import os
import re
import sys

from core.logger import fail, get_logger
from db.connection import connect
from engine.session import session
from ops import ntfy_client, risk_alerts

log = get_logger("ops.risk_sentinel")
MANAGED = ("CRON_STALL", "QUEUE_STUCK", "AUTH_SPIKE", "TELEMETRY_DRIFT")
STALL_MIN, QUEUE_MIN, LOCK_MIN, MIRROR_MIN = 70, 90, 45, 180


def _minutes(conn, sql):
    row = conn.execute(f"SELECT extract(epoch FROM now() - ({sql})) / 60").fetchone()
    return None if row is None or row[0] is None else int(row[0])


def detect(conn):
    """[(key, severity, category, title, detail)] currently firing."""
    out = []
    warm = _minutes(conn, "SELECT max(created_at_utc) FROM ops_events WHERE workflow = 'recovery_warmup'")
    if warm is None or warm > STALL_MIN:
        out.append(("cron:recovery_warmup", "CRITICAL", "CRON_STALL", "Warm-up runner has not run for over 70 minutes",
                    f"last run {warm if warm is not None else 'never'} min ago"))
    roll = _minutes(conn, "SELECT max(updated_at) FROM dashboard_daily_rollups")
    if roll is None or roll > STALL_MIN:
        out.append(("cron:rollup_mirror", "CRITICAL", "CRON_STALL", "Rollup runner has not run for over 70 minutes",
                    f"last rollup {roll if roll is not None else 'never'} min ago"))
    stuck = conn.execute("SELECT count(*) FROM warmup_reply_queue WHERE sent_at_utc IS NULL "
                         "AND reply_after < now() - make_interval(mins => %s)", (QUEUE_MIN,)).fetchone()[0]
    if stuck:
        out.append(("queue:warmup_reply", "WARN", "QUEUE_STUCK", "Warm-up replies overdue by over 90 minutes", f"{stuck} rows"))
    locks = conn.execute("SELECT count(*) FROM outreach_messages WHERE status = 'SENDING_LOCKED' "
                         "AND locked_at_utc < now() - make_interval(mins => %s)", (LOCK_MIN,)).fetchone()[0]
    if locks:
        out.append(("queue:sending_locked", "CRITICAL", "QUEUE_STUCK", "Send locks stuck over 45 minutes", f"{locks} rows"))
    auth = conn.execute("SELECT count(*) FROM sender_accounts WHERE status = 'AUTH_PAUSED'").fetchone()[0]
    if auth:
        out.append(("auth:paused", "CRITICAL", "AUTH_SPIKE", "Mailbox login failing (auth-paused)", f"{auth} mailboxes"))
    pauses = conn.execute("SELECT count(*) FROM admin_audit_log WHERE action = 'AUTO_PAUSE' "
                          "AND created_at_utc > now() - interval '6 hours'").fetchone()[0]
    if pauses:
        out.append(("auth:auto_pause_spike", "CRITICAL" if pauses >= 2 else "WARN", "AUTH_SPIKE",
                    "Mailboxes auto-paused in the last 6 hours", f"{pauses} pauses"))
    mirror = _minutes(conn, "SELECT max((metrics_json->>'mirror_exported_at')::timestamptz) FROM dashboard_daily_rollups")
    if mirror is not None and mirror > MIRROR_MIN:
        out.append(("mirror:export", "WARN", "TELEMETRY_DRIFT", "Lead Sending Mirror export is over 180 minutes old",
                    f"last export {mirror} min ago"))
    return out


def sweep(conn, tenant_id="agency_self"):
    """Store what fires, resolve what stopped. Returns (new critical titles, open count, resolved count)."""
    firing = detect(conn)
    fresh = [t for key, sev, cat, t, d in firing if risk_alerts.raise_alert(conn, tenant_id, key, sev, cat, t, d) and sev == "CRITICAL"]
    closed = risk_alerts.resolve_missing(conn, tenant_id, MANAGED, [f[0] for f in firing])
    return fresh, len(risk_alerts.open_alerts(conn, tenant_id)), closed


def smoke(conn, tenant_id, failed_code=None):
    """Post-deploy result. A failure opens one CRITICAL DEPLOY_SMOKE alert; a pass resolves it. Returns True if new."""
    if failed_code is None:
        risk_alerts.resolve_key(conn, tenant_id, "deploy:smoke")
        return False
    code = re.sub(r"[^A-Za-z0-9_:.-]", "", str(failed_code))[:60] or "UNKNOWN"
    category = "MODEL_404" if code.startswith("gemini") else "DEPLOY_SMOKE"
    return risk_alerts.raise_alert(conn, tenant_id, "deploy:smoke", "CRITICAL", category, "Post-deploy health check failed", code)


def push(titles, env):
    for title in titles:
        ntfy_client.notify("Risk Shield: CRITICAL", title, ntfy_client.URGENT, env)


def main(argv=None, env=None, connect_fn=connect):
    argv, env = (sys.argv[1:] if argv is None else argv), (os.environ if env is None else env)
    tenant = env.get("TENANT_ID", "agency_self")
    try:
        with session(connect_fn, tenant) as conn:
            if argv[:1] == ["smoke-fail"]:
                fresh = ["Post-deploy health check failed"] if smoke(conn, tenant, (argv[1:] or ["UNKNOWN"])[0]) else []
                opened, closed = 1, 0
            elif argv[:1] == ["smoke-ok"]:
                smoke(conn, tenant)
                fresh, opened, closed = [], 0, 1
            else:
                fresh, opened, closed = sweep(conn, tenant)
    except Exception as exc:
        fail("ops.risk_sentinel", exc)
        return 1
    push(fresh, env)
    log.info("risk sentinel done", new_critical=len(fresh), open=opened, resolved=closed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
