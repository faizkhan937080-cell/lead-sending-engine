"""Shared setup for the inbox / recovery tests."""
from datetime import datetime, timedelta, timezone

from engine import warmup
from inbox import pipeline, mime_decode
from tests.helpers import add_lead, add_sender
from tests.mail_kit import raw

NOW = datetime(2026, 3, 10, 15, 0, tzinfo=timezone.utc)          # a Tuesday
TENANT = "agency_self"


def world(pg, n=1, status="CONTACTED", step=1, **lead_cols):
    """One ACTIVE sender + n contacted leads, each with a SENT touch-1 (Message-ID <o{i}@gmail.example>)."""
    sid = add_sender(pg, "faiz@gmail.example", daily_limit=15, auto_saves_sent=True)
    ids = []
    for i in range(1, n + 1):
        lid = add_lead(pg, f"p{i}@co{i}.example", full_name=f"Person Number{i}", company_name=f"Zeta Corp{i}",
                       company_domain=f"co{i}.example", country_iso2="US", status=status, sequence_step=step,
                       sticky_sender_id=sid, next_send_at_utc=NOW + timedelta(days=3), lead_score=70, **lead_cols)
        sent(pg, sid, lid, 1, f"<o{i}@gmail.example>", "Quick question")
        ids.append(lid)
    return sid, ids


def sent(pg, sid, lid, touch, mid, subject, status="SENT", at=None, **cols):
    at = at or NOW - timedelta(days=1)
    row = pg.execute(
        "INSERT INTO outreach_messages (tenant_id, lead_id, sender_id, touch_number, subject, body_text, "
        "message_id_header, status, counted_utc_date, sent_at_utc) VALUES ('agency_self', %s, %s, %s, %s, 'body', %s, "
        "%s, %s, %s) RETURNING id", (lid, sid, touch, subject, mid, status, at.date(), at)).fetchone()[0]
    for k, v in cols.items():
        pg.execute(f"UPDATE outreach_messages SET {k} = %s WHERE id = %s", (v, row))
    return row


def ctx(pg, sid, now=NOW):
    from senders.sender_state import load_sender
    own = frozenset(r[0] for r in pg.execute("SELECT email FROM sender_accounts").fetchall())
    return pipeline.Context(TENANT, load_sender(pg, sid), own, now)


def inbound(frm, subject="Re: Quick question", body="Yes, sounds good.", labels=(), **headers):
    return mime_decode.decode(raw(frm, "faiz@gmail.example", subject, body, **headers), labels)


def one(pg, sql, *params):
    return pg.execute(sql, params).fetchone()[0]
