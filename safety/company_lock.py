"""Same-company lock (L5, X4). One job: only one lead per company is worked at a time.

The lock is one atomic INSERT ... ON CONFLICT DO NOTHING on company_locks, held 7-10 days
(never longer than safety_guard.MAX_SAME_COMPANY_DAYS). Free-mail domains are never locked.
"""
from safety.freemail import domain_of, is_free_mail
from safety.safety_guard import MAX_SAME_COMPANY_DAYS

MIN_LOCK_DAYS = 7


def lock_days(days=None):
    """Clamp a requested lock length into the 7..10 day range."""
    try:
        wanted = int(days) if days is not None else MIN_LOCK_DAYS
    except (TypeError, ValueError):
        wanted = MIN_LOCK_DAYS
    return max(MIN_LOCK_DAYS, min(wanted, MAX_SAME_COMPANY_DAYS))


def acquire_company_lock(conn, tenant_id, company_domain, lead_id, days=None):
    """True if this lead may contact the company now (lock won, already ours, or not lockable)."""
    domain = domain_of(company_domain)
    if not domain or is_free_mail(domain):
        return True
    conn.execute(
        "DELETE FROM company_locks WHERE tenant_id = %s AND company_domain = %s "
        "AND locked_until_utc <= now()", (tenant_id, domain))
    won = conn.execute(
        """INSERT INTO company_locks (tenant_id, company_domain, locked_by_lead_id, locked_until_utc)
           VALUES (%s, %s, %s, now() + make_interval(days => %s))
           ON CONFLICT (tenant_id, company_domain) DO NOTHING RETURNING 1""",
        (tenant_id, domain, lead_id, lock_days(days))).fetchone()
    if won:
        return True
    holder = conn.execute(
        "SELECT locked_by_lead_id FROM company_locks WHERE tenant_id = %s "
        "AND company_domain = %s AND locked_until_utc > now()", (tenant_id, domain)).fetchone()
    return holder is not None and holder[0] == lead_id


def release_company_lock(conn, tenant_id, company_domain, lead_id):
    """Drop the lock if this lead holds it; True if one was released."""
    row = conn.execute(
        "DELETE FROM company_locks WHERE tenant_id = %s AND company_domain = %s "
        "AND locked_by_lead_id = %s RETURNING 1",
        (tenant_id, domain_of(company_domain), lead_id)).fetchone()
    return row is not None
