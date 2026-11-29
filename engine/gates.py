"""Per-lead safety gates before a send (L4, L5, M2, SD3). One job: yes/no + reason.

Order: suppression, send window, SEG block, company lock (touch 1 only, skipped in dry runs). Daily limit and the
kill-switch are handled by the sender loop. Returns None when clear, else a short reason code.
"""
from safety.company_lock import acquire_company_lock
from safety.freemail import domain_of
from safety.send_window import is_send_time
from safety.suppression import check_suppressed, seg_blocked
from sync import mx_lookup


def check_lead(conn, tenant_id, sender_email, lead, now, enforce_window=True, lock=True):
    if check_suppressed(conn, tenant_id, lead["email_lower"], lead.get("company_domain")):
        return "suppressed"
    if enforce_window and not is_send_time(now, lead.get("country_iso2"), lead.get("state_or_city")):
        return "outside_window"
    cached = mx_lookup.read_cache(conn, [domain_of(lead["email_lower"])])
    info = cached.get(domain_of(lead["email_lower"]))
    if info and seg_blocked(sender_email, is_seg=info[1]):
        return "seg_blocked"
    if lock and lead["sequence_step"] == 0 and not acquire_company_lock(
            conn, tenant_id, lead.get("company_domain"), lead["id"]):
        return "company_locked"
    return None
