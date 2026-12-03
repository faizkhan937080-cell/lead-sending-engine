"""Prepare one email (gates -> 3-stage copy -> MIME). One job: lead -> ready message or a reason."""
from copy_engine import composer, overrides, subseq
from copy_engine.mime_builder import build_message, new_message_id
from engine import outbox
from engine.gates import check_lead
from safety.company_lock import release_company_lock


def prepare(conn, tenant_id, sender, lead, now, *, dry, hook, studies, env, enforce_window, chooser=None):
    """Returns (reason, None) when skipped, or ('ready', (draft, message, message_id, parents))."""
    touch = subseq.touch_of(lead)
    reason = check_lead(conn, tenant_id, sender["email"], lead, now, enforce_window, lock=not dry)
    if reason:
        return reason, None
    first_subject, parents, _ = outbox.thread_info(conn, tenant_id, lead["id"])
    draft = composer.compose(lead, touch, sender["display_name"] or "", first_subject=first_subject,
                             studies=studies, env=env, chooser=chooser,
                             custom=overrides.load(conn, tenant_id))
    bad = "copy_error" if not draft.ok else "hook_skipped" if hook and hook(lead, draft) is False else None
    if bad:
        if not dry:
            release_company_lock(conn, tenant_id, lead.get("company_domain"), lead["id"])
            if bad == "copy_error":
                outbox.mark_copy_error(conn, tenant_id, lead["id"], sender["id"], touch, draft.errors)
        return bad, None
    if dry:
        return "would_send", None
    mid = new_message_id(sender["email"])
    msg = build_message(sender["email"], sender["display_name"], lead["email_lower"], draft.subject,
                        draft.text, mid, first_subject, parents)
    return "ready", (draft, msg, mid, parents)
