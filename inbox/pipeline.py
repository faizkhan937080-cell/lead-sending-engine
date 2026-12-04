"""The 4-step inbound pipeline (X13-X17, SD11, SD21, OS1, OS2, MA6). One job: one message -> one outcome.

Order is fixed:  [1] bounce/DSN  ->  [2] our own warm-up / mailboxes  ->  [2.5] bot engine on thread matches  ->  [3] auto-responder + OOO
 ->  [3.5] promo / automated / newsletter drop (hard, even on a lead address)  ->  [4] 3-key thread match, else a
reply-looking cross-domain referral, else DROPPED (nothing unknown is ever saved: /inbox is leads only, PR #29).
Intent comes from visible_reply only (OS1); referral matching uses full_body only (MA6).
`ctx` collects work that must happen AFTER the DB session closes (alerts, Gmail drafts).
"""
from dataclasses import dataclass, field

from engine import bot_actions, bot_detector, bot_rules, warmup
from inbox import approval_loop, bounce_handler, classifier, filters, lead_gate, matcher, ooo
from sync import statuses

ZONES = {"IN": "Asia/Kolkata"}


@dataclass
class Context:
    tenant_id: str
    sender: dict
    own_emails: frozenset
    now: object
    env: dict = None
    alerts: list = field(default_factory=list)       # [(text, priority)]
    drafts: list = field(default_factory=list)       # [(queue_id, to, subject, body, in_reply_to)]


def _lead(conn, lead_id):
    return conn.execute("SELECT email_lower, full_name, country_iso2, status, company_name FROM leads WHERE id = %s",
                        (lead_id,)).fetchone()


def _reply(conn, ctx, lead_id, intent, inbound):
    email, name, country, _, company = _lead(conn, lead_id)
    if intent == "OPT_OUT":
        return approval_loop.opt_out(conn, ctx.tenant_id, lead_id, email, inbound.from_addr)
    approval_loop.stop_followups(conn, lead_id, statuses.PAUSED_REFERRAL if intent == "REFERRAL_HOT" else statuses.REPLIED)
    zone = ZONES.get((country or "").upper())
    qid, _, body, alert = approval_loop.queue_reply(
        conn, ctx.tenant_id, ctx.sender, lead_id, intent, inbound, ctx.now, (name or "").split(" ")[0], zone,
        " / ".join(x for x in (name, company) if x))
    ctx.alerts.append(alert)
    ctx.drafts.append((qid, inbound.from_addr, inbound.subject, body, inbound.message_id))
    return intent


def _is_warmup(message_id, token):
    try:
        return warmup.is_warmup_message(message_id, token)
    except RuntimeError:                      # WARMUP_HMAC_KEY not set: nothing can be ours
        return False


def process(conn, ctx, inbound):
    """Outcome code. Never contains an address or message text."""
    if inbound.dsn is not None:                                              # [1]
        return bounce_handler.handle(conn, ctx.tenant_id, ctx.sender["id"], inbound.dsn, ctx.now)
    if filters.is_self(inbound, ctx.own_emails, _is_warmup):                 # [2]
        return "IGNORED_SELF"
    thread = matcher.match_thread(conn, ctx.tenant_id, inbound)
    bot = None
    if thread:                                                               # [2.5] bot engine (PR #38)
        learned = bot_rules.lookup(conn, ctx.tenant_id, bot_detector.fingerprint(inbound))
        bot = bot_detector.analyze(inbound, learned, ctx.now.date())
        if bot["confirmed"]:
            return bot_actions.apply(conn, ctx, thread["lead_id"], inbound, bot)
        owner_human = bot["evidence"]["rule"] == "OWNER_MARKED_HUMAN"
        if bot["probability"] >= bot_detector.POSSIBLE or owner_human:       # possible bot / owner said human: a person decides
            out = _reply(conn, ctx, thread["lead_id"], classifier.classify(inbound.visible_reply), inbound)
            bot_actions.annotate(conn, ctx.tenant_id, thread["lead_id"], inbound, bot)
            return out
    if filters.is_auto(inbound) or filters.is_ooo(inbound):                  # [3]
        if thread and filters.is_ooo(inbound):
            resume = ooo.resume_at(inbound.visible_reply or inbound.subject, ctx.now)
            conn.execute("UPDATE leads SET next_send_at_utc = greatest(coalesce(next_send_at_utc, %s), %s) "
                         "WHERE id = %s AND status = %s", (resume, resume, thread["lead_id"], statuses.CONTACTED))
            approval_loop.record_quiet(conn, ctx.tenant_id, ctx.sender["id"], thread["lead_id"], "OOO", inbound, "INFO")
            return "OOO_RESCHEDULED"
        return "AUTO_IGNORED"
    if lead_gate.is_blocked(inbound) or (thread is None and filters.is_promo(inbound)):    # [3.5]
        return "PROMO_DROPPED"
    if thread:                                                               # [4] thread keys
        out = _reply(conn, ctx, thread["lead_id"], classifier.classify(inbound.visible_reply), inbound)
        bot_actions.annotate(conn, ctx.tenant_id, thread["lead_id"], inbound, bot)
        return out
    referral = lead_gate.looks_like_reply(inbound) and matcher.match_referral(conn, ctx.tenant_id, inbound, ctx.now)
    if referral:
        return _reply(conn, ctx, referral["lead_id"], "REFERRAL_HOT", inbound)
    return "NOT_A_LEAD"
