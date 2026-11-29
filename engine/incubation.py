"""Country-scoped auto-incubation (M5). One job: pull a failing sender out of cold sending.

Per geo_pool, over the last 14 days, an ACTIVE sender goes to INCUBATION (back to warm-up) if its
bounce rate is >= 2.0% (with at least 2 bounces), or its reply rate is 40% or more worse than the
median of its pool-mates. Pools never affect each other: a bad US day does not touch IN or UK.
"""
import statistics

from psycopg.types.json import Jsonb

from safety.safety_guard import MAX_BOUNCE_RATE

WINDOW_DAYS = 14
MIN_SENT = 20
WORSE_BY = 0.40


def pool_stats(conn, geo_pool, tenant_id=None):
    """{sender_id: (sent, bounced, replies)} for ACTIVE senders in one pool."""
    rows = conn.execute(
        """SELECT s.id,
             count(m.id) FILTER (WHERE m.status IN ('SENT', 'BOUNCED')),
             count(m.id) FILTER (WHERE m.status = 'BOUNCED'),
             (SELECT count(*) FROM approval_queue a WHERE a.sender_id = s.id
                AND a.created_at > now() - make_interval(days => %s))
           FROM sender_accounts s LEFT JOIN outreach_messages m ON m.sender_id = s.id
             AND m.sent_at_utc > now() - make_interval(days => %s)
           WHERE s.geo_pool = %s AND s.status = 'ACTIVE' AND (%s::text IS NULL OR s.tenant_id = %s)
           GROUP BY s.id""", (WINDOW_DAYS, WINDOW_DAYS, geo_pool, tenant_id, tenant_id)).fetchall()
    return {r[0]: (r[1], r[2], r[3]) for r in rows}


def flagged(stats):
    """Sender ids to incubate, from {id: (sent, bounced, replies)} of ONE pool."""
    rates = {i: r / s for i, (s, _, r) in stats.items() if s >= MIN_SENT}
    out = {}
    for sender_id, (sent, bounced, _) in stats.items():
        if sent and bounced >= 2 and bounced / sent >= MAX_BOUNCE_RATE:
            out[sender_id] = "bounce_rate"
            continue
        peers = [v for k, v in rates.items() if k != sender_id]
        if sender_id in rates and peers:
            median = statistics.median(peers)
            if median > 0 and rates[sender_id] <= median * (1 - WORSE_BY):
                out[sender_id] = "reply_rate"
    return out


def run_incubation(conn, tenant_id=None):
    """Evaluate every pool separately; returns {geo_pool: {sender_id: reason}}."""
    result = {}
    for pool in ("US", "IN", "UK"):
        bad = flagged(pool_stats(conn, pool, tenant_id))
        for sender_id, reason in bad.items():
            conn.execute("UPDATE sender_accounts SET status = 'INCUBATION', warmup_day = 0, "
                         "updated_at = now() WHERE id = %s", (sender_id,))
            conn.execute("INSERT INTO admin_audit_log (tenant_id, actor_email, action, target_id, "
                         "metadata_json) VALUES (%s, 'system', 'AUTO_INCUBATION', %s, %s)",
                         (tenant_id or "agency_self", str(sender_id), Jsonb({"pool": pool, "why": reason})))
        if bad:
            result[pool] = bad
    return result
