"""ML warehouse capture (PR #34). One job: copy anonymized outcome facts into the ml_* tables.

Zero raw PII: leads and senders are stored as salted HMAC-SHA256 hashes only; no email, name, domain, subject or body
ever reaches an ml_* row. Runners call `safe_sweep` after their own work; it never raises, so a failed ML insert can
never fail the email or warm-up workflow. Every row has a deterministic key, so repeated sweeps are idempotent.
"""
import hashlib
import hmac
from datetime import datetime, timezone

from core.logger import get_logger
from engine.session import session

SCHEMA_VERSION = 1
LOOKBACK_DAYS = 3
log = get_logger("analytics.ml_capture")

OUTCOMES_SQL = """
SELECT m.id, m.lead_id, m.status, m.copy_angle_id, m.sent_at_utc, s.geo_pool, s.warmup_day, s.id,
       l.signal_category, l.deal_stage, l.deal_value_usd,
       COALESCE(array_length(regexp_split_to_array(trim(COALESCE(m.body_text, '')), '\\s+'), 1), 0)
FROM outreach_messages m JOIN sender_accounts s ON s.id = m.sender_id JOIN leads l ON l.id = m.lead_id
WHERE m.tenant_id = %s AND m.status IN ('SENT', 'BOUNCED') AND m.sent_at_utc > %s"""
REPLIES_SQL = """
SELECT a.id, a.lead_id, a.intent_class, a.created_at, l.deal_stage, l.deal_value_usd,
       (SELECT min(m.sent_at_utc) FROM outreach_messages m WHERE m.lead_id = a.lead_id AND m.status = 'SENT')
FROM approval_queue a JOIN leads l ON l.id = a.lead_id WHERE a.tenant_id = %s AND a.created_at > %s"""
PLACEMENT_SQL = """
SELECT sender_id, count(*) FILTER (WHERE placement <> 'SPAM'), count(*) FILTER (WHERE placement = 'SPAM'),
       count(*) FILTER (WHERE rescued) FROM seed_placement_logs WHERE tested_at_utc > %s GROUP BY sender_id"""
SENDERS_SQL = """
SELECT s.id, s.provider, s.warmup_day, s.daily_limit, s.daily_sent_utc, s.status,
       count(m.id) FILTER (WHERE m.status = 'BOUNCED'), count(m.id)
FROM sender_accounts s LEFT JOIN outreach_messages m ON m.sender_id = s.id AND m.sent_at_utc > %s
WHERE s.tenant_id = %s GROUP BY s.id"""


def salt_from(env):
    raw = (env or {}).get("ML_HASH_SALT") or (env or {}).get("FERNET_MASTER_KEY") or ""
    return hashlib.sha256(("ml-salt:" + raw).encode()).digest()


def hash_id(salt, kind, value):
    return hmac.new(salt, f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()[:32]


def _pct(part, whole):
    return round(100.0 * part / whole, 2) if whole else None


def _outcomes(conn, salt, tenant, since):
    place = {r[0]: ("INBOX" if r[1] else "SPAM" if r[2] else "UNKNOWN") for r in conn.execute(PLACEMENT_SQL, (since,))}
    rows = []
    for (mid, lead, status, angle, sent, geo, wday, sid, signal, stage, usd, words) in conn.execute(
            OUTCOMES_SQL, (tenant, since)):
        rows.append((tenant, SCHEMA_VERSION, f"m{mid}:{status}", "SENT" if status == "SENT" else "BOUNCE",
                     hash_id(salt, "lead", lead), geo, signal, angle, "v1", words, sent.hour, sent.weekday(), wday,
                     place.get(sid, "UNKNOWN"), status == "BOUNCED", stage, usd, None, None))
    for (aid, lead, intent, at, stage, usd, first) in conn.execute(REPLIES_SQL, (tenant, since)):
        lat = int((at - first).total_seconds() // 60) if first else None
        rows.append((tenant, SCHEMA_VERSION, f"a{aid}", "REPLY", hash_id(salt, "lead", lead), None, None, None, None,
                     None, at.hour, at.weekday(), None, "UNKNOWN", False, stage, usd, intent, lat))
    return rows


def _insert_outcomes(conn, rows):
    cols = ("tenant_id, schema_version, event_key, event_type, entity_hash, geo_pool, signal_type, copy_angle, "
            "template_version, word_count, send_hour_utc, send_day_of_week, sender_warmup_day, placement_outcome, "
            "bounced, deal_stage, pipeline_usd, reply_category, reply_latency_mins")
    for full in rows:
        conn.execute(f"INSERT INTO ml_outreach_outcomes ({cols}) VALUES ({', '.join(['%s'] * 19)}) "
                     "ON CONFLICT (tenant_id, event_key) DO NOTHING", full)
    return len(rows)


def _snapshots(conn, salt, tenant, now):
    since, day, n = now.replace(hour=0, minute=0, second=0, microsecond=0), now.date().isoformat(), 0
    pl = {r[0]: r[1:] for r in conn.execute(PLACEMENT_SQL, (now.replace(year=now.year - 1),))}
    for (sid, prov, wday, cap, sent, status, bounced, total) in conn.execute(
            SENDERS_SQL, (since.replace(year=since.year - 1), tenant)).fetchall():
        inbox, spam, rescued = pl.get(sid, (0, 0, 0))
        conn.execute(
            "INSERT INTO ml_deliverability_snapshots (tenant_id, schema_version, snapshot_key, sender_hash, "
            "provider_type, warmup_day, daily_cap, sent_count, rescue_count, inbox_rate, spam_rate, bounce_rate_14d, "
            "auth_errors, auto_paused, pause_reason) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (tenant_id, snapshot_key) DO UPDATE SET sent_count = EXCLUDED.sent_count, "
            "inbox_rate = EXCLUDED.inbox_rate, spam_rate = EXCLUDED.spam_rate, auto_paused = EXCLUDED.auto_paused",
            (tenant, SCHEMA_VERSION, f"s{sid}:{day}", hash_id(salt, "sender", sid), prov, wday, cap, sent, rescued,
             _pct(inbox, inbox + spam), _pct(spam, inbox + spam), _pct(bounced, total), 1 if status == "AUTH_PAUSED"
             else 0, status in ("AUTH_PAUSED", "THROTTLE_COOLDOWN"), status if status in ("AUTH_PAUSED",
                                                                                          "THROTTLE_COOLDOWN") else None))
        n += 1
    return n


def sweep(connect_fn, tenant_id="agency_self", env=None, now=None):
    now, salt = now or datetime.now(timezone.utc), salt_from(env)
    since = datetime.fromtimestamp(now.timestamp() - LOOKBACK_DAYS * 86400, timezone.utc)
    with session(connect_fn, tenant_id) as conn:
        out = {"outcomes": _insert_outcomes(conn, _outcomes(conn, salt, tenant_id, since)),
               "snapshots": _snapshots(conn, salt, tenant_id, now)}
    return out


def safe_sweep(connect_fn, tenant_id="agency_self", env=None, now=None):
    """Never raises: an ML failure must not fail the core email, warm-up or mirror workflow."""
    try:
        return sweep(connect_fn, tenant_id, env, now)
    except Exception as exc:  # noqa: BLE001 - deliberate: log the class only, no payload (zero PII)
        log.warning("ml capture skipped", error=type(exc).__name__)
        return None
