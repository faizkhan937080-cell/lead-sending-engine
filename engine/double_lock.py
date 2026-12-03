"""Sending double-lock (PR #25). One job: the last check before any cold email leaves, read live from Neon.

All three must hold, otherwise nothing is sent: (a) GLOBAL_SEND_ENABLED on AND DRY_RUN off, (b) the lead is
APPROVED (first touches), (c) the mailbox is ACTIVE AND verified_placement_pass (latest placement window
>= 95% inbox). Follow-ups to a lead that was already approved and contacted keep their own gates.
"""
from safety.kill_switch import is_global_send_enabled, read_flag
from senders import sender_state
from sync.statuses import APPROVED


def mailbox_reason(sender):
    if not sender or sender["status"] != "ACTIVE":
        return "sender_not_active"
    return None if sender["verified_placement_pass"] else "placement_not_verified"


def lead_reason(lead):
    first_touch = lead["sequence_step"] == 0 and not lead.get("subsequence")
    return "lead_not_approved" if first_touch and lead["status"] != APPROVED else None


def check(conn, sender_id, lead):
    """Reason string when the send must stop, else None. Reloads the mailbox so a fresh pause is honoured."""
    if not is_global_send_enabled(conn):
        return "kill_switch"
    if read_flag(conn, "DRY_RUN", True):
        return "dry_run"
    return mailbox_reason(sender_state.load_sender(conn, sender_id)) or lead_reason(lead)
