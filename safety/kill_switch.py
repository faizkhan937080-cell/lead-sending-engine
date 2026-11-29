"""Global send kill-switch (B7, Z3, SD7). One job: say whether sending is allowed, and stop it.

The code may only turn GLOBAL_SEND_ENABLED off. Turning it on is an owner decision.
Auto-halt (Z3): paused senders > 20% of the fleet with at least 3 paused, or, for a
small fleet (fewer than 10 senders), at least 50% paused.
"""
from psycopg.types.json import Jsonb

PAUSED_STATUSES = ("AUTH_PAUSED", "THROTTLE_COOLDOWN")
FLEET_STATUSES = ("ACTIVE", "WARMUP") + PAUSED_STATUSES


def read_flag(conn, key, default=False):
    """Boolean system_config flag; a missing row or odd value is `default`."""
    row = conn.execute("SELECT value FROM system_config WHERE key = %s", (key,)).fetchone()
    if row is None:
        return default
    return str(row[0]).strip().lower() == "true"


def is_global_send_enabled(conn):
    """B7: one-row check. Missing row means disabled (fail closed)."""
    return read_flag(conn, "GLOBAL_SEND_ENABLED", default=False)


def should_halt(paused_count, total):
    """Z3 thresholds in integer math (no float edge cases)."""
    if total <= 0 or paused_count <= 0:
        return False
    big_share = paused_count * 5 > total and paused_count >= 3   # ratio > 0.20
    small_fleet = total < 10 and paused_count * 2 >= total        # ratio >= 0.50
    return big_share or small_fleet


def fleet_counts(conn, tenant_id=None):
    """(paused, total) over senders that are part of the live fleet."""
    row = conn.execute(
        """SELECT count(*) FILTER (WHERE status = ANY(%s)), count(*) FROM sender_accounts
           WHERE status = ANY(%s) AND (%s::text IS NULL OR tenant_id = %s)""",
        (list(PAUSED_STATUSES), list(FLEET_STATUSES), tenant_id, tenant_id)).fetchone()
    return row[0], row[1]


def auto_global_halt(conn, tenant_id=None):
    """SD7: switch sending off when the fleet looks unhealthy. Returns what happened."""
    paused, total = fleet_counts(conn, tenant_id)
    halted = False
    if should_halt(paused, total):
        done = conn.execute(
            "UPDATE system_config SET value = 'false', updated_at = now() "
            "WHERE key = 'GLOBAL_SEND_ENABLED' AND value <> 'false' RETURNING 1").fetchone()
        halted = done is not None
        if halted:
            conn.execute(
                "INSERT INTO admin_audit_log (tenant_id, actor_email, action, metadata_json) "
                "VALUES (%s, 'system', 'AUTO_GLOBAL_HALT', %s)",
                (tenant_id or "agency_self", Jsonb({"paused": paused, "total": total})))
    return {"halted": halted, "paused": paused, "total": total}
