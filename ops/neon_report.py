"""Neon status report (PR #32). One job: print aggregate, PII-free numbers so the owner can verify the live database.

Prints mailbox handles (the part before @ of the owner's own mailboxes) with their status, lead counts per status,
the latest backup row and the newest table row counts. Never prints a lead email, a password, a reply or a URL.
"""
from db.connection import connect, set_tenant_context

TENANT = "agency_self"
TABLES = ("copy_angles", "copy_templates", "ml_outreach_outcomes", "ml_deliverability_snapshots", "ml_human_feedback")


def _warmup_lines(conn):
    """Warm-up telemetry (PR #38 audit): numbers only, never an address or text."""
    out = ["== warm-up mailboxes (handle, last_warmup_utc_date, daily_sent_utc, cold cap)"]
    for h, d, n, cap in conn.execute("SELECT split_part(split_part(email, '@', 1), '.', 1), last_warmup_utc_date, daily_sent_utc, daily_limit "
                                     "FROM sender_accounts WHERE status IN ('WARMUP','ACTIVE','INCUBATION') ORDER BY id"):
        out.append(f"{h} warmed_on={d} daily_sent_utc={n} cap={cap}")
    out.append("== ops_events last 3 days (kind, events, total n)")
    out += [f"{k} {c} {t}" for k, c, t in conn.execute(
        "SELECT kind, count(*), coalesce(sum(n), 0) FROM ops_events WHERE created_at_utc > now() - interval '3 days' GROUP BY 1 ORDER BY 1")]
    out.append("== ops_events per day (UTC date, workflow runs seen)")
    out += [f"{d} {c}" for d, c in conn.execute(
        "SELECT created_at_utc::date, count(DISTINCT date_trunc('hour', created_at_utc)) FROM ops_events WHERE workflow = 'recovery_warmup' "
        "GROUP BY 1 ORDER BY 1 DESC LIMIT 5")]
    out.append("== warmup_reply_queue (total, sent, pending, due now)")
    out.append(str(conn.execute("SELECT count(*), count(sent_at_utc), count(*) FILTER (WHERE sent_at_utc IS NULL), "
                                "count(*) FILTER (WHERE sent_at_utc IS NULL AND reply_after <= now()) FROM warmup_reply_queue").fetchone()))
    out.append("== placement (placement, rescued, n)")
    out += [f"{p} {r} {n}" for p, r, n in conn.execute("SELECT placement, rescued, count(*) FROM seed_placement_logs GROUP BY 1, 2 ORDER BY 1, 2")]
    out.append("== placement checks per mailbox (handle, n, last)")
    out += [f"{h} {n} {t}" for h, n, t in conn.execute(
        "SELECT split_part(s.email, '@', 1), count(p.id), max(p.tested_at_utc) FROM sender_accounts s "
        "LEFT JOIN seed_placement_logs p ON p.sender_id = s.id WHERE s.status <> 'REMOVED' GROUP BY 1 ORDER BY 1")]
    out.append("== warmup_sends today (handle, kind, n)")
    out += [f"{h} {k} {n}" for h, k, n in conn.execute(
        "SELECT split_part(s.email, '@', 1), w.kind, count(*) FROM warmup_sends w JOIN sender_accounts s ON s.id = w.sender_id "
        "WHERE w.utc_date = (now() AT TIME ZONE 'UTC')::date GROUP BY 1, 2 ORDER BY 1, 2")]
    return out


def main():
    conn = connect()
    set_tenant_context(conn, TENANT)
    out = ["== mailboxes (handle, status, warmup_day, password-wiped)"]
    for h, st, d, wiped in conn.execute("SELECT split_part(split_part(email, '@', 1), '.', 1), status, warmup_day, sender_credentials_enc = 'gAAAAA-removed-mailbox' "
                                        "FROM sender_accounts ORDER BY id"):
        out.append(f"{h} {st} day={d} wiped={wiped}")
    out.append("== leads by status")
    out += [f"{s} {n}" for s, n in conn.execute("SELECT status, count(*) FROM leads GROUP BY 1 ORDER BY 1")]
    out += _warmup_lines(conn)
    out.append("== last backup")
    row = conn.execute("SELECT created_at_utc, status, slot_used, size_bytes, left(sha256_checksum, 12), verified "
                       "FROM backup_runs ORDER BY id DESC LIMIT 1").fetchone()
    out.append(str(row))
    out.append("== table rows")
    for t in TABLES:
        found = conn.execute("SELECT to_regclass(%s)", (t,)).fetchone()[0]
        out.append(f"{t} {conn.execute(f'SELECT count(*) FROM {t}').fetchone()[0] if found else 'missing'}")
    print("\n".join(out))
    conn.rollback()


if __name__ == "__main__":
    main()
