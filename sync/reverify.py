"""Just-in-time re-verification (X19). One job: refresh only tomorrow's stale leads.

Instead of re-verifying the whole list, pick the ~100-200 STALE_REVERIFY_REQUIRED leads that
are scheduled to send tomorrow (UTC). Cheap local DNS MX check first (no MX = invalid, no API
credit spent), then the paid API via REVERIFY_API_KEY (a key separate from extraction's).
Also: flag NEW leads verified > 21d ago (X3), archive untouched stale leads > 90d as
EXPIRED_STALE, and release EXHAUSTED_COOLDOWN leads after 90 days (back to STALE: they must
be re-verified before any new contact).

verifier(email, api_key) -> 'valid' | 'invalid' | anything else (= leave for later).
"""
from datetime import datetime, time, timedelta, timezone

from core.logger import get_logger
from db.connection import set_tenant_context
from safety.freemail import domain_of
from sync import mx_lookup
from sync.statuses import (COOLDOWN, COOLDOWN_DAYS, EXPIRE_AFTER_DAYS, EXPIRED, INVALID, NEW,
                           STALE, STALE_AFTER_DAYS)

BATCH_MAX = 200
KEY_ENV = "REVERIFY_API_KEY"
log = get_logger("sync.reverify")


class ReverifyConfigError(RuntimeError):
    """REVERIFY_API_KEY is missing."""


def _move(conn, tenant_id, to_status, where, days):
    sql = (f"UPDATE leads SET status = %s, updated_at = now() WHERE tenant_id = %s AND {where} "
           "< now() - make_interval(days => %s) RETURNING 1")
    return len(conn.execute(sql, (to_status, tenant_id, days)).fetchall())


def maintenance(conn, tenant_id):
    """X3 + X19 housekeeping. Order matters: flag, then expire, then release cooldowns."""
    return {
        "flagged": _move(conn, tenant_id, STALE, f"status = '{NEW}' AND verified_at", STALE_AFTER_DAYS),
        "expired": _move(conn, tenant_id, EXPIRED, f"status = '{STALE}' AND verified_at", EXPIRE_AFTER_DAYS),
        "released": _move(conn, tenant_id, STALE, f"status = '{COOLDOWN}' AND updated_at", COOLDOWN_DAYS),
    }


def select_batch(conn, tenant_id, now):
    """Stale leads whose next send falls on tomorrow (UTC), best score first."""
    start = datetime.combine(now.date() + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return conn.execute(
        "SELECT id, email_lower FROM leads WHERE tenant_id = %s AND status = %s "
        "AND next_send_at_utc >= %s AND next_send_at_utc < %s ORDER BY lead_score DESC, id LIMIT %s",
        (tenant_id, STALE, start, start + timedelta(days=1), BATCH_MAX)).fetchall()


def verify_all(batch, verifier, api_key, resolver=None):
    """[(lead_id, 'valid'|'invalid'|'skip')] with no DB connection open."""
    results = []
    for lead_id, email in batch:
        found = mx_lookup.lookup(domain_of(email), resolver)
        if found is None:
            verdict = "skip"                      # DNS trouble: try again another day
        elif found[0] == "NO_MX":
            verdict = "invalid"                   # free local check, no API credit
        else:
            try:
                verdict = verifier(email, api_key)
            except Exception as exc:              # one bad call must not stop the batch
                log.warning("verifier failed", error=type(exc).__name__)
                verdict = "skip"
        results.append((lead_id, verdict if verdict in ("valid", "invalid") else "skip"))
    return results


def apply_results(conn, tenant_id, results):
    counts = {"valid": 0, "invalid": 0, "skip": 0}
    for lead_id, verdict in results:
        counts[verdict] += 1
        if verdict == "valid":
            sql, new = "status = %s, verified_at = now()", NEW
        elif verdict == "invalid":
            sql, new = "status = %s", INVALID
        else:
            continue
        conn.execute(f"UPDATE leads SET {sql}, updated_at = now() WHERE id = %s AND tenant_id = %s "
                     "AND status = %s", (new, lead_id, tenant_id, STALE))
    return counts


def run_reverify(connect_fn, tenant_id, verifier, env, resolver=None, now=None):
    """Maintenance + next-day batch. Three short DB sessions, DNS/API between them."""
    api_key = env.get(KEY_ENV)
    if not api_key:
        raise ReverifyConfigError(f"{KEY_ENV} is not set")
    now = now or datetime.now(timezone.utc)
    with connect_fn() as conn, conn.transaction():
        set_tenant_context(conn, tenant_id)
        summary = maintenance(conn, tenant_id)
        batch = select_batch(conn, tenant_id, now)
    results = verify_all(batch, verifier, api_key, resolver)
    with connect_fn() as conn, conn.transaction():
        set_tenant_context(conn, tenant_id)
        summary.update(apply_results(conn, tenant_id, results))
    return summary
