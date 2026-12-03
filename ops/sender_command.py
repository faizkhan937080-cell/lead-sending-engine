"""Dashboard command SET_SENDER (PR #18). One job: set ONE mailbox's status and/or daily cap, then audit it.

The worker re-checks everything the form checked. The cap is clamped to the provider's hard ceiling with
safety.safety_guard.clamp_daily_limit (SD3, IP1), so no screen input can go above it. AUTH_PAUSED and
THROTTLE_COOLDOWN belong to the engine and are never overwritten. It never touches DRY_RUN or GLOBAL_SEND_ENABLED.
Result codes only (never an address).
"""
import json
from datetime import datetime, timezone

from db.connection import set_tenant_context
from ops import sender_lifecycle
from safety.safety_guard import clamp_daily_limit

STATUSES = ("INCUBATION", "WARMUP", "ACTIVE", "STANDBY")
ENGINE_OWNED = ("AUTH_PAUSED", "THROTTLE_COOLDOWN", "AUTO_PAUSED", "PAUSED", "REMOVED")


def _cap(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def lifecycle(tenant_id, payload, connect_fn):
    action = str(payload.get("action"))
    try:
        sender_id = int(payload["sender_id"])
    except (KeyError, TypeError, ValueError):
        return "NOT_FOUND"
    if action not in sender_lifecycle.AUDIT:
        return "BAD_ACTION"
    with connect_fn() as conn, conn.transaction():
        set_tenant_context(conn, tenant_id)
        return sender_lifecycle.apply(conn, tenant_id, sender_id, action, str(payload.get("actor") or "dashboard")[:120])


def set_sender(tenant_id, payload, env, connect_fn):
    if payload.get("action"):
        return lifecycle(tenant_id, payload, connect_fn)
    status, raw_cap = payload.get("status"), payload.get("cap")
    if status is not None and status not in STATUSES:
        return "BAD_STATUS"
    if raw_cap is not None and _cap(raw_cap) is None:
        return "BAD_CAP"
    if status is None and raw_cap is None:
        return "NO_CHANGE"
    try:
        sender_id = int(payload["sender_id"])
    except (KeyError, TypeError, ValueError):
        return "NOT_FOUND"
    with connect_fn() as conn, conn.transaction():
        set_tenant_context(conn, tenant_id)
        row = conn.execute("SELECT provider, status, daily_limit FROM sender_accounts WHERE tenant_id = %s AND id = %s "
                           "FOR UPDATE", (tenant_id, sender_id)).fetchone()
        if row is None:
            return "NOT_FOUND"
        provider, old_status, old_cap = row
        if old_status in ENGINE_OWNED:
            return "ENGINE_OWNED"
        new_status = status or old_status
        new_cap = old_cap if raw_cap is None else clamp_daily_limit(provider, _cap(raw_cap))
        if (new_status, new_cap) == (old_status, old_cap):
            return "NO_CHANGE"
        conn.execute("UPDATE sender_accounts SET status = %s, daily_limit = %s, updated_at = now() WHERE id = %s",
                     (new_status, new_cap, sender_id))
        meta = {"from_status": old_status, "to_status": new_status, "from_cap": old_cap, "to_cap": new_cap,
                "capped": raw_cap is not None and new_cap < _cap(raw_cap),
                "timestamp_utc": datetime.now(timezone.utc).isoformat()}
        conn.execute("INSERT INTO admin_audit_log (tenant_id, actor_email, action, target_id, metadata_json) "
                     "VALUES (%s, %s, 'SET_SENDER', %s, %s::jsonb)",
                     (tenant_id, str(payload.get("actor") or "dashboard")[:120], str(sender_id), json.dumps(meta)))
    return "SENDER_UPDATED_CAPPED" if meta["capped"] else "SENDER_UPDATED"
