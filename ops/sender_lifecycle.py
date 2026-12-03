"""Mailbox lifecycle (PR #29). One job: PAUSE, RESUME or REMOVE one mailbox for the dashboard control panel, and audit it.

PAUSE remembers the old status and RESUME puts it back. REMOVE archives: the Fernet password is overwritten (the
column only accepts a Fernet-looking token, so a fixed dead token is stored), the cap goes to 0, leads pinned to it
are released, and every historical outreach_messages row stays (foreign keys intact). Codes only, never an address.
"""
import json
from datetime import datetime, timezone

LIVE = ("INCUBATION", "WARMUP", "ACTIVE", "STANDBY")
DEAD_TOKEN = "gAAAAA-removed-mailbox"
AUDIT = {"PAUSE": "PAUSE_SENDER", "RESUME": "RESUME_SENDER", "REMOVE": "REMOVE_SENDER"}


def apply(conn, tenant_id, sender_id, action, actor):
    row = conn.execute("SELECT status, paused_from FROM sender_accounts WHERE tenant_id = %s AND id = %s FOR UPDATE",
                       (tenant_id, sender_id)).fetchone()
    if row is None:
        return "NOT_FOUND"
    status, was = row
    if action == "PAUSE" and status in LIVE:
        conn.execute("UPDATE sender_accounts SET status = 'PAUSED', paused_from = %s, updated_at = now() WHERE id = %s",
                     (status, sender_id))
        after = "PAUSED"
    elif action == "RESUME" and status == "PAUSED":
        after = was if was in LIVE else "STANDBY"
        conn.execute("UPDATE sender_accounts SET status = %s, paused_from = NULL, updated_at = now() WHERE id = %s",
                     (after, sender_id))
    elif action == "REMOVE" and status != "REMOVED":
        conn.execute("UPDATE sender_accounts SET status = 'REMOVED', paused_from = NULL, daily_limit = 0, "
                     "sender_credentials_enc = %s, updated_at = now() WHERE id = %s", (DEAD_TOKEN, sender_id))
        conn.execute("UPDATE leads SET sticky_sender_id = NULL WHERE sticky_sender_id = %s", (sender_id,))
        after = "REMOVED"
    else:
        return "NOT_ALLOWED"
    meta = {"from_status": status, "to_status": after, "timestamp_utc": datetime.now(timezone.utc).isoformat()}
    conn.execute("INSERT INTO admin_audit_log (tenant_id, actor_email, action, target_id, metadata_json) "
                 "VALUES (%s, %s, %s, %s, %s::jsonb)", (tenant_id, actor, AUDIT[action], str(sender_id), json.dumps(meta)))
    return {"PAUSE": "SENDER_PAUSED", "RESUME": "SENDER_RESUMED", "REMOVE": "SENDER_REMOVED"}[action]
