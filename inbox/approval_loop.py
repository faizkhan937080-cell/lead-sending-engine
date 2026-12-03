"""Approval loop (B2, X22, SD2, SD13, SD16). One job: what happens to a lead after a reply.

stop_followups   POSITIVE / QUESTION / UNCERTAIN / REFERRAL_HOT / OPT_OUT: no more automatic emails
opt_out          TENANT_SCOPED suppression (SD16) + lead UNSUBSCRIBED
queue_reply      approval_queue row with a 30-minute SLA (SD13), new action_uuid (SD2), draft text
escalate_overdue SD13: one more urgent push for each item past its SLA
Returns alert texts instead of sending them, so no DB session is open during an HTTP call.
"""
from datetime import timedelta

from inbox import drafts
from safety.suppression import add_suppression
from sync import statuses

SLA = timedelta(minutes=30)
TEXT_CAP = 4000
ALERT = {"POSITIVE": "Positive reply", "QUESTION": "Question from a lead", "REFERRAL_HOT": "Hot referral",
         "UNCERTAIN": "Unclear reply"}


def stop_followups(conn, lead_id, status=statuses.REPLIED):
    conn.execute("UPDATE leads SET status = %s, next_send_at_utc = NULL, hold_started_utc = NULL, "
                 "updated_at = now() WHERE id = %s", (status, lead_id))


def opt_out(conn, tenant_id, lead_id, lead_email, from_addr):
    for address in {a for a in (lead_email, from_addr) if a}:
        add_suppression(conn, tenant_id, "EMAIL", "OPT_OUT", email=address)
    stop_followups(conn, lead_id, statuses.UNSUBSCRIBED)
    return "OPT_OUT"


def queue_reply(conn, tenant_id, sender, lead_id, intent, inbound, now, first_name="", slot_zone=None, who=""):
    """Insert one PENDING item; returns (queue_id, action_uuid, draft_body, alert)."""
    body = drafts.build_body(intent, first_name, sender["display_name"], slot_zone, now)
    row = conn.execute(
        "INSERT INTO approval_queue (tenant_id, lead_id, sender_id, latest_msg_id, from_email, "
        "reply_visible_text, reply_full_text, intent_class, draft_body, sla_due_at_utc, status) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'PENDING') RETURNING id, action_uuid",
        (tenant_id, lead_id, sender["id"], inbound.message_id, inbound.from_addr,
         inbound.visible_reply[:TEXT_CAP], inbound.full_body[:TEXT_CAP], intent, body, now + SLA)).fetchone()
    label = f"{ALERT.get(intent, 'Reply')} from {who}" if who else ALERT.get(intent, "Reply")
    alert = (f"{label} waiting. Reply within 30 min.", 3 if intent == "UNCERTAIN" else 5)
    return row[0], str(row[1]), body, alert


def record_quiet(conn, tenant_id, sender_id, lead_id, intent, inbound, status):
    """UNTRACKED / OOO rows: kept for the dashboard, never pushed to the phone."""
    conn.execute(
        "INSERT INTO approval_queue (tenant_id, lead_id, sender_id, latest_msg_id, from_email, "
        "reply_visible_text, reply_full_text, intent_class, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (tenant_id, lead_id, sender_id, inbound.message_id, inbound.from_addr, inbound.visible_reply[:TEXT_CAP],
         inbound.full_body[:TEXT_CAP], intent, status))


def escalate_overdue(conn, now):
    """SD13: PENDING items past sla_due_at_utc get one escalation. Returns how many."""
    return conn.execute(
        "UPDATE approval_queue SET escalated_at_utc = %s WHERE status = 'PENDING' AND sla_due_at_utc < %s "
        "AND escalated_at_utc IS NULL RETURNING 1", (now, now)).rowcount
