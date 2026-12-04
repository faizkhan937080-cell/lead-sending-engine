"""Warm-up telemetry (PR #38, WU1). One job: today's warm-up numbers per mailbox, never an address or text.

Warm-Up Sent Today = fresh peer mails; Peer Replies Sent Today = replies + two-turn follow-ups;
Pending Reply Queue = replies not sent yet; Spam Rescues = warm-up mails moved from Spam to INBOX today.
"""


def today(conn, day, tenant_id="agency_self"):
    """{sender_id: {warmup_sent, peer_replies, pending_queue, spam_rescues}} for the UTC date `day`."""
    out = {}
    blank = lambda: {"warmup_sent": 0, "peer_replies": 0, "pending_queue": 0, "spam_rescues": 0}
    for sid, kind, n in conn.execute("SELECT sender_id, kind, count(*) FROM warmup_sends WHERE tenant_id = %s "
                                     "AND utc_date = %s GROUP BY 1, 2", (tenant_id, day)):
        out.setdefault(sid, blank())["warmup_sent" if kind == "FRESH" else "peer_replies"] += n
    for sid, n in conn.execute("SELECT replier_sender_id, count(*) FROM warmup_reply_queue WHERE tenant_id = %s "
                               "AND sent_at_utc IS NULL GROUP BY 1", (tenant_id,)):
        out.setdefault(sid, blank())["pending_queue"] = n
    for sid, n in conn.execute("SELECT sender_id, coalesce(sum(n), 0) FROM ops_events WHERE tenant_id = %s AND kind = 'spam_rescued' "
                               "AND created_at_utc::date = %s AND sender_id IS NOT NULL GROUP BY 1", (tenant_id, day)):
        out.setdefault(sid, blank())["spam_rescues"] = int(n)
    return out
