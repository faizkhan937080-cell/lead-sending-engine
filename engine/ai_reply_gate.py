"""AI Auto-Reply hard gate (PR #39, RB1). One job: no AI-written reply leaves unless EVERY switch is ON.

Levels: GLOBAL and MAILBOX must be explicitly AI_AUTO (the default is Manual). A THREAD is ON unless the owner set it to
Manual. Checked twice: when a queued reply is released, and again right before the SMTP send in ops/reply_command.py.
"""
import json


def level_mode(conn, tenant_id, level, ref=""):
    row = conn.execute("SELECT mode FROM ai_reply_settings WHERE tenant_id = %s AND level = %s AND ref = %s",
                       (tenant_id, level, str(ref))).fetchone()
    return row[0] if row else None


def allowed(conn, tenant_id, sender_id, approval_id):
    """True only when global + mailbox are AI_AUTO and the thread is not set to Manual."""
    return (level_mode(conn, tenant_id, "GLOBAL") == "AI_AUTO"
            and level_mode(conn, tenant_id, "MAILBOX", sender_id) == "AI_AUTO"
            and level_mode(conn, tenant_id, "THREAD", approval_id) != "MANUAL")


def release_due(conn, tenant_id, now):
    """Move every QUEUED reply whose 2-minute undo window is over to a SEND_REPLY command, or BLOCKED if a switch is OFF."""
    rows = conn.execute("SELECT id, approval_id, sender_id, subject, body FROM ai_reply_queue WHERE tenant_id = %s "
                        "AND status = 'QUEUED' AND send_after_utc <= %s ORDER BY id", (tenant_id, now)).fetchall()
    out = {"released": 0, "blocked": 0}
    for qid, approval_id, sender_id, subject, body in rows:
        if not allowed(conn, tenant_id, sender_id, approval_id):
            conn.execute("UPDATE ai_reply_queue SET status = 'BLOCKED' WHERE id = %s", (qid,))
            out["blocked"] += 1
            continue
        payload = {"approval_id": approval_id, "body": body, "subject": subject or "", "auto": True}
        conn.execute("INSERT INTO dashboard_commands (tenant_id, command, action_uuid, payload_json, actor_email) "
                     "VALUES (%s, 'SEND_REPLY', gen_random_uuid(), %s, 'claude-brain@auto-reply')", (tenant_id, json.dumps(payload)))
        conn.execute("UPDATE ai_reply_queue SET status = 'RELEASED' WHERE id = %s", (qid,))
        out["released"] += 1
    return out
