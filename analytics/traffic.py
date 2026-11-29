"""Sending traffic numbers (SD17, SD18). One job: how much is going out, how fast, and when it will finish.

emails_sent_last_60m and avg_gap_seconds are rolling; eta_completion_ist = now + (leads still due) divided
by the last-hour pace, shown in IST. No pace (nothing sent in the last hour) -> no ETA.
"""
from datetime import timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def sent_today(conn, today):
    return conn.execute("SELECT count(*) FROM outreach_messages WHERE status IN ('SENT', 'BOUNCED') "
                        "AND counted_utc_date = %s", (today,)).fetchone()[0]


def last_hour(conn, now):
    """(emails_sent_last_60m, avg_gap_seconds or None)."""
    sent, gap = conn.execute(
        "SELECT count(*), avg(gap) FROM (SELECT extract(epoch FROM sent_at_utc - lag(sent_at_utc) OVER "
        "(PARTITION BY sender_id ORDER BY sent_at_utc)) AS gap FROM outreach_messages WHERE status IN "
        "('SENT', 'BOUNCED') AND sent_at_utc >= %s AND sent_at_utc <= %s) t", (now - timedelta(hours=1), now)).fetchone()
    return sent, round(float(gap), 1) if gap is not None else None


def remaining_due(conn, now, approval_mode):
    first = ["APPROVED"] if approval_mode else ["NEW", "APPROVED"]
    return conn.execute(
        "SELECT count(*) FROM leads WHERE (sequence_step = 0 AND status = ANY(%s) AND "
        "(next_send_at_utc IS NULL OR next_send_at_utc <= %s)) OR (status = 'CONTACTED' AND "
        "sequence_step BETWEEN 1 AND 3 AND next_send_at_utc <= %s)", (first, now, now)).fetchone()[0]


def eta_ist(now, remaining, per_hour):
    if not per_hour or remaining <= 0:
        return None
    return (now + timedelta(hours=remaining / per_hour)).astimezone(IST).strftime("%Y-%m-%d %H:%M IST")


def split_today(conn, today, column):
    """{value: emails sent today} grouped by a lead column (country_iso2 or industry_tag)."""
    assert column in ("country_iso2", "industry_tag")
    rows = conn.execute(
        f"SELECT coalesce(nullif(l.{column}, ''), 'UNKNOWN'), count(*) FROM outreach_messages m JOIN leads l "
        f"ON l.id = m.lead_id WHERE m.status IN ('SENT', 'BOUNCED') AND m.counted_utc_date = %s "
        f"GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 15", (today,)).fetchall()
    return {k: v for k, v in rows}


def metrics(conn, now, approval_mode):
    today = now.date()
    last60, gap = last_hour(conn, now)
    left = remaining_due(conn, now, approval_mode)
    country = split_today(conn, today, "country_iso2")
    return {"emails_sent_today": sent_today(conn, today), "emails_sent_last_60m": last60,
            "avg_gap_seconds": gap, "leads_still_due": left, "eta_completion_ist": eta_ist(now, left, last60),
            "country_split": {c: country.get(c, 0) for c in ("US", "IN", "UK")},
            "industry_breakdown": split_today(conn, today, "industry_tag")}
