"""Batch writer (S1-S3, X3, MA2, N1, Z1). One job: sheet rows -> leads, or the dead letter.

Per row: map by header name, apply suppression + country/PECR/DPDP rules, then dual-dedup
upsert. A bad row never stops the batch: it is quarantined in sync_dead_letter with a reason
that contains no row data. Each row runs in its own savepoint.
"""
from collections import Counter
from datetime import datetime, timezone

import psycopg
from psycopg.types.json import Jsonb

from safety.country_rules import check_country_policy
from safety.freemail import domain_of
from safety.kill_switch import read_flag
from safety.suppression import check_suppressed
from sync.lead_upsert import upsert_lead
from sync.sheet_mapping import RowError, initial_status, map_row
from sync.statuses import DNC, NEW


def quarantine(conn, sheet_id, tab, row_number, headers, values, reason):
    """S1: park an unusable row (replacing an older entry for the same row)."""
    payload = dict(zip(headers, values), _tab=tab)
    conn.execute(
        "DELETE FROM sync_dead_letter WHERE sheet_id = %s AND row_number = %s "
        "AND raw_payload_json->>'_tab' = %s", (sheet_id, row_number, tab))
    conn.execute(
        "INSERT INTO sync_dead_letter (sheet_id, row_number, raw_payload_json, error_reason) "
        "VALUES (%s, %s, %s, %s)", (sheet_id, row_number, Jsonb(payload), reason))


def decide_status(conn, tenant_id, lead, dpdp_strict, now):
    """DNC if suppressed, a country/PECR/DPDP hold code, STALE if old, else NEW."""
    if check_suppressed(conn, tenant_id, lead["email_lower"], lead["company_domain"]):
        return DNC
    return (check_country_policy(lead["country"], lead["email_lower"], lead["phone"],
                                 lead["email_source"], dpdp_strict)
            or initial_status(lead["verified_at"], now))


def process_rows(conn, tenant_id, sheet_id, tab, headers, numbered_rows, mx_info, now=None):
    """Import (row_number, cells) pairs inside the caller's transaction; returns counts."""
    now = now or datetime.now(timezone.utc)
    dpdp_strict = read_flag(conn, "INDIA_DPDP_STRICT_MODE")
    counts = Counter()
    for number, values in numbered_rows:
        if not any(str(v).strip() for v in values):
            counts["empty"] += 1
            continue
        try:
            with conn.transaction():
                lead = map_row(headers, values)
                provider = mx_info.get(domain_of(lead["email_lower"]), (None, False))[0]
                lead["mx_provider"] = provider or lead["mx_hint"]
                lead["status"] = decide_status(conn, tenant_id, lead, dpdp_strict, now)
                result = upsert_lead(conn, tenant_id, lead)
        except RowError as exc:
            quarantine(conn, sheet_id, tab, number, headers, values, str(exc))
            counts["dead_letter"] += 1
            continue
        except psycopg.Error:
            quarantine(conn, sheet_id, tab, number, headers, values, "database rejected row")
            counts["dead_letter"] += 1
            continue
        counts[result] += 1
        if result in ("inserted", "updated") and lead["status"] != NEW:
            counts["held"] += 1
    return dict(counts)
