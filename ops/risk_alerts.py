"""Risk alert store (PR #42). One job: open, refresh, resolve and acknowledge rows in system_risk_alerts.

Every text field is short and zero-PII: codes, counts and minutes only. An email-like or secret-like value is
refused before it reaches the table (it would land in a public dashboard and a phone push).
"""
import re

SEVERITIES = ("INFO", "WARN", "CRITICAL")
CATEGORIES = ("CODE_RISK", "DEPLOY_SMOKE", "CRON_STALL", "QUEUE_STUCK", "AUTH_SPIKE", "TELEMETRY_DRIFT", "MODEL_404")
_UNSAFE = re.compile(r"[^\s@]+@[^\s@]+\.[A-Za-z]{2,}|sk-ant-|AIza|ghp_|github_pat_|postgres(ql)?://|PRIVATE KEY")


class UnsafeAlert(ValueError):
    """An alert text looked like PII or a secret."""


def safe(text, limit):
    text = str(text or "")[:limit]
    if _UNSAFE.search(text):
        raise UnsafeAlert("alert text must not hold an address or a secret")
    return text


def raise_alert(conn, tenant_id, key, severity, category, title, detail=""):
    """Open the alert (True = new) or refresh last_seen_at of the live one with the same key (False)."""
    if severity not in SEVERITIES or category not in CATEGORIES:
        raise ValueError("bad severity or category")
    title, detail = safe(title, 160), safe(detail, 400)
    live = conn.execute("SELECT id FROM system_risk_alerts WHERE tenant_id = %s AND alert_key = %s AND status <> 'RESOLVED'",
                        (tenant_id, key)).fetchone()
    if live:
        conn.execute("UPDATE system_risk_alerts SET last_seen_at = now(), severity = %s, title = %s, detail_safe = %s "
                     "WHERE id = %s", (severity, title, detail, live[0]))
        return False
    conn.execute("INSERT INTO system_risk_alerts (tenant_id, alert_key, severity, category, title, detail_safe) "
                 "VALUES (%s, %s, %s, %s, %s, %s)", (tenant_id, key, severity, category, title, detail))
    return True


def resolve_missing(conn, tenant_id, categories, firing_keys):
    """Auto-resolve live alerts of these categories whose key is no longer firing. Returns how many closed."""
    rows = conn.execute("UPDATE system_risk_alerts SET status = 'RESOLVED', resolved_at = now() WHERE tenant_id = %s "
                        "AND status <> 'RESOLVED' AND category = ANY(%s) AND NOT (alert_key = ANY(%s)) RETURNING id",
                        (tenant_id, list(categories), list(firing_keys))).fetchall()
    return len(rows)


def resolve_key(conn, tenant_id, key):
    return conn.execute("UPDATE system_risk_alerts SET status = 'RESOLVED', resolved_at = now() WHERE tenant_id = %s "
                        "AND alert_key = %s AND status <> 'RESOLVED' RETURNING id", (tenant_id, key)).fetchone() is not None


def open_alerts(conn, tenant_id):
    return conn.execute("SELECT alert_key, severity, category, title FROM system_risk_alerts WHERE tenant_id = %s "
                        "AND status <> 'RESOLVED' ORDER BY id", (tenant_id,)).fetchall()
