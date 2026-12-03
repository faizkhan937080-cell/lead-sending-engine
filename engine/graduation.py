"""Strict graduation gate (PR #23). One job: decide if a WARMUP mailbox has EARNED the ACTIVE status.

Needs real live placement data: at least 10 checks spread over at least 14 days AND at least 95% of the
latest checks in the Primary inbox. No data (or too little) means the mailbox stays in WARMUP. There is no
"day 21 always passes" and no "fewer than 3 tests passes" any more.
"""
MIN_CHECKS, MIN_SPAN_DAYS, MIN_WARMUP_DAY = 10, 14, 14
MIN_INBOX_SHARE, WINDOW = 0.95, 20


def stats(conn, sender_id):
    """(total checks, days between first and last check, inbox share of the latest WINDOW checks)."""
    total, span = conn.execute(
        "SELECT count(*), coalesce(extract(epoch FROM max(tested_at_utc) - min(tested_at_utc)) / 86400, 0) "
        "FROM seed_placement_logs WHERE sender_id = %s", (sender_id,)).fetchone()
    rows = conn.execute("SELECT placement FROM seed_placement_logs WHERE sender_id = %s "
                        "ORDER BY tested_at_utc DESC, id DESC LIMIT %s", (sender_id, WINDOW)).fetchall()
    share = sum(r[0] == "PRIMARY" for r in rows) / len(rows) if rows else 0.0
    return total, float(span), share


def passes(conn, sender_id, warmup_day):
    total, span, share = stats(conn, sender_id)
    return (warmup_day >= MIN_WARMUP_DAY and total >= MIN_CHECKS and span >= MIN_SPAN_DAYS
            and share >= MIN_INBOX_SHARE)
