"""Who gets mailed next (OS4, CQ8). One job: pick due leads for one sender, best first.

Priority: lead_score >= 85 first (P1), then follow-ups before new leads, then higher score.
With APPROVAL_MODE on, first emails go only to leads the owner marked APPROVED.
Follow-ups always use the same mailbox as touch 1 (needed for threading).
"""
from copy_engine import subseq
from sync.statuses import APPROVED, CONTACTED, DNC, HUMAN_HANDOFF, INVALID, NEW, SOFT_EXHAUSTED, UNSUBSCRIBED

NEVER_MAIL = (UNSUBSCRIBED, DNC, INVALID, SOFT_EXHAUSTED, "BOUNCED", HUMAN_HANDOFF)

LEAD_COLS = ("id", "email_lower", "full_name", "company_name", "company_domain", "industry_tag",
             "country_iso2", "state_or_city", "audit_fact", "signal_category", "evidence_snippet",
             "lead_score", "sequence_step", "status", "role_title", "subsequence", "subsequence_step")


def first_touch_statuses(approval_mode):
    return [APPROVED] if approval_mode else [NEW, APPROVED]


def select_candidates(conn, tenant_id, sender_id, approval_mode, now, limit=50):
    rows = conn.execute(
        f"""SELECT {", ".join(LEAD_COLS)} FROM leads WHERE tenant_id = %s AND (
              (sequence_step = 0 AND status = ANY(%s)
                 AND (sticky_sender_id IS NULL OR sticky_sender_id = %s)
                 AND (next_send_at_utc IS NULL OR next_send_at_utc <= %s))
           OR (status = %s AND sticky_sender_id = %s AND next_send_at_utc <= %s
                 AND sequence_step BETWEEN 1 AND 3 AND subsequence IS NULL)
           OR (subsequence = ANY(%s) AND subsequence_due_utc <= %s AND sticky_sender_id = %s
                 AND sequence_step >= 1 AND status <> ALL(%s)))
           ORDER BY (lead_score >= 85) DESC, (sequence_step > 0) DESC, lead_score DESC, id
           LIMIT %s""",
        (tenant_id, first_touch_statuses(approval_mode), sender_id, now, CONTACTED, sender_id, now,
         list(subseq.PLAN), now, sender_id, list(NEVER_MAIL), limit)).fetchall()
    leads = [dict(zip(LEAD_COLS, r)) for r in rows]
    for lead in leads:
        lead["country_iso2"] = lead["country_iso2"] or ""
    return leads


def approve_leads(conn, tenant_id, lead_ids):
    """Owner action: let these NEW leads receive a first email while APPROVAL_MODE is on."""
    return conn.execute(
        "UPDATE leads SET status = %s, updated_at = now() WHERE tenant_id = %s AND id = ANY(%s) "
        "AND status = %s RETURNING 1", (APPROVED, tenant_id, list(lead_ids), NEW)).rowcount
