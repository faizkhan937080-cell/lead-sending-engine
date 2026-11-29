"""Thread matcher + cross-domain referral matcher (X16, SD11, SD21, MA6). One job: whose email is this?

match_thread  3 keys, in order: (1) In-Reply-To / References -> our Message-ID, (2) exact From
              address = a lead we mailed, (3) same subject + same company domain. Uses full text keys only.
match_referral  an unmatched clean human email that MENTIONS someone we mailed in the last 45 days
              (company, website domain, address or our Message-ID) in subject or full_body.
"""
import re

from inbox.mime_decode import all_addresses

REFERRAL_DAYS = 45
MIN_NAME_LEN = 4
NAME_STOPLIST = frozenset({"group", "digital", "global", "solutions", "services", "company", "technologies",
                           "systems", "media", "labs", "studio", "india", "partners", "consulting"})
_RE_PREFIX = re.compile(r"^\s*((re|fwd?|aw|sv)\s*:\s*)+", re.I)


def norm_subject(subject):
    return _RE_PREFIX.sub("", str(subject or "")).strip().lower()


def match_thread(conn, tenant_id, inbound):
    """{'lead_id', 'outreach_id', 'how'} or None."""
    ids = [i for i in (inbound.in_reply_to, *inbound.references) if i]
    if ids:
        row = conn.execute(
            "SELECT lead_id, id FROM outreach_messages WHERE tenant_id = %s AND message_id_header = ANY(%s) "
            "ORDER BY touch_number DESC LIMIT 1", (tenant_id, ids)).fetchone()
        if row:
            return {"lead_id": row[0], "outreach_id": row[1], "how": "message_id"}
    row = conn.execute(
        "SELECT l.id, (SELECT m.id FROM outreach_messages m WHERE m.lead_id = l.id ORDER BY m.touch_number DESC "
        "LIMIT 1) FROM leads l WHERE l.tenant_id = %s AND l.email_lower = %s AND EXISTS "
        "(SELECT 1 FROM outreach_messages m WHERE m.lead_id = l.id)", (tenant_id, inbound.from_addr)).fetchone()
    if row:
        return {"lead_id": row[0], "outreach_id": row[1], "how": "from_address"}
    domain = inbound.from_addr.rsplit("@", 1)[-1]
    subject = norm_subject(inbound.subject)
    if domain and subject:
        row = conn.execute(
            "SELECT l.id, m.id FROM outreach_messages m JOIN leads l ON l.id = m.lead_id WHERE m.tenant_id = %s "
            "AND l.company_domain = %s AND lower(regexp_replace(m.subject, '^((re|fwd?)\\s*:\\s*)+', '', 'i')) = %s "
            "ORDER BY m.touch_number DESC LIMIT 1", (tenant_id, domain, subject)).fetchone()
        if row:
            return {"lead_id": row[0], "outreach_id": row[1], "how": "subject_domain"}
    return None


def _hits(lead, hay, addresses):
    email, domain, name, mid = lead
    if email and (email in addresses or email in hay):
        return "email"
    uid = mid.strip("<>").split("@")[0] if mid else ""
    if len(uid) >= 12 and uid in hay:
        return "message_id"
    if domain and re.search(rf"(?<![a-z0-9-]){re.escape(domain)}(?![a-z0-9-])", hay):
        return "domain"
    if name and len(name) >= MIN_NAME_LEN and name not in NAME_STOPLIST and re.search(
            rf"(?<![a-z0-9]){re.escape(name)}(?![a-z0-9])", hay):
        return "company"
    return None


def match_referral(conn, tenant_id, inbound, now):
    """{'lead_id', 'how'} for the first contacted lead the email talks about, else None."""
    hay = f"{inbound.subject}\n{inbound.full_body}".lower()
    addresses = all_addresses(inbound)
    rows = conn.execute(
        "SELECT l.id, l.email_lower, lower(l.company_domain), lower(l.company_name), "
        "(SELECT m.message_id_header FROM outreach_messages m WHERE m.lead_id = l.id AND m.status = 'SENT' "
        "ORDER BY m.touch_number DESC LIMIT 1) FROM leads l WHERE l.tenant_id = %s AND EXISTS ("
        "SELECT 1 FROM outreach_messages m WHERE m.lead_id = l.id AND m.status = 'SENT' "
        "AND m.sent_at_utc > %s - make_interval(days => %s)) ORDER BY l.id", (tenant_id, now, REFERRAL_DAYS)).fetchall()
    for lead_id, email, domain, name, mid in rows:
        how = _hits((email, domain, name, mid), hay, addresses)
        if how:
            return {"lead_id": lead_id, "how": how}
    return None
