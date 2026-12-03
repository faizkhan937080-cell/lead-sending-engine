"""Dashboard command handlers (DS2, SD2, SD9). One job: run ONE queued dashboard command.

Each handler returns a short result code (never PII). The dashboard has no SMTP, IMAP, Google or
erasure code of its own: it only queues rows in dashboard_commands, and these handlers do the work.
"""
import os

from db import erase_lead
from db.connection import connect, set_tenant_context
from inbox.approve_send import approve_and_send
from ops.sender_command import set_sender
from ops.reply_command import send_reply
from ops.suppression_command import add_rule


def approve_send(tenant_id, payload, env, connect_fn):
    return approve_and_send(connect_fn, tenant_id, payload["action_uuid"], payload["expected_msg_id"],
                            key=env.get("FERNET_MASTER_KEY"))


def human_reply(tenant_id, payload, env, connect_fn):
    return send_reply(connect_fn, tenant_id, payload, env.get("FERNET_MASTER_KEY"))


def reverse_dnc(tenant_id, payload, env, connect_fn):
    from adapters.google_drive import make_sheet_client
    from sync import reverse_dnc as flow
    return f"appended={flow.flush(connect_fn, make_sheet_client(), env["LEAD_SHEET_ID"], tenant_id)}"


def sync_now(tenant_id, payload, env, connect_fn):
    from adapters.google_drive import make_sheet_client
    from sync import sync_bridge
    totals = sync_bridge.run_sync(connect_fn, make_sheet_client(), env["LEAD_SHEET_ID"], tenant_id=tenant_id)
    return "synced=" + str(sum(v for v in totals.values() if isinstance(v, int)))


def erase(tenant_id, payload, env, connect_fn):
    with connect_fn() as conn, conn.transaction():
        set_tenant_context(conn, tenant_id)
        row = conn.execute("SELECT email_lower FROM leads WHERE tenant_id = %s AND id = %s",
                           (tenant_id, int(payload["lead_id"]))).fetchone()
    if row is None:
        return "NOT_FOUND"
    with connect_fn() as conn:
        erase_lead.erase_lead(conn, tenant_id, row[0])
    return "ERASED"


HANDLERS = {"APPROVE_SEND": approve_send, "REVERSE_DNC": reverse_dnc, "SYNC_NOW": sync_now,
            "ERASE_LEAD": erase, "ADD_SUPPRESSION": add_rule, "SET_SENDER": set_sender,
            "SEND_REPLY": human_reply}


def run_one(command, tenant_id, payload, env=None, connect_fn=connect):
    return HANDLERS[command](tenant_id, payload or {}, os.environ if env is None else env, connect_fn)
