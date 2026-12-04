"""Bot actions (PR #38, BOT3-BOT4). One job: what happens to the lead and the inbox row once a mail is a CONFIRMED bot.

A confirmed bot never locks HUMAN_HANDOFF and never pushes a phone alert. It is saved as an `Automated / Bots` row.
BOT_OOO resumes the sequence at return date + 2 days (else +7); BOT_TICKET_ACK only logs; BOT_CHALLENGE flags the
lead CHALLENGE_SKIPPED (a verification link is never opened); BOT_JOB_CHANGE_REFERRAL stops the old sequence and keeps
the referred contact on the row for a 1-click approval card.
"""
import json
from datetime import datetime, timedelta, timezone

from engine import bot_detector
from inbox import approval_loop, ooo
from sync import statuses

TEXT_CAP = 4000
OOO_EXTRA_DAYS = 2


def save(conn, tenant_id, sender_id, lead_id, inbound, res, referral=None, status="INFO", intent="BOT"):
    conn.execute(
        "INSERT INTO approval_queue (tenant_id, lead_id, sender_id, latest_msg_id, from_email, reply_visible_text, "
        "reply_full_text, intent_class, status, bot_probability, bot_type, bot_evidence, bot_fingerprint, bot_referral) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (tenant_id, lead_id, sender_id, inbound.message_id, inbound.from_addr, inbound.visible_reply[:TEXT_CAP],
         inbound.full_body[:TEXT_CAP], intent, status, res["probability"], res["type"], json.dumps(res["evidence"]),
         res["fingerprint"], json.dumps(referral) if referral else None))


def annotate(conn, tenant_id, lead_id, inbound, res):
    """Possible / human replies keep their normal row; add the bot numbers so the ring can show them."""
    conn.execute("UPDATE approval_queue SET bot_probability = %s, bot_type = %s, bot_evidence = %s, bot_fingerprint = %s "
                 "WHERE tenant_id = %s AND lead_id = %s AND latest_msg_id = %s",
                 (res["probability"], res["type"], json.dumps(res["evidence"]), res["fingerprint"], tenant_id, lead_id,
                  inbound.message_id))


def apply(conn, ctx, lead_id, inbound, res):
    """Run the BOT4 action for a confirmed bot. Returns the pipeline outcome code (no address, no text)."""
    kind, now = res["type"], ctx.now
    referral = bot_detector.referral_of(inbound) if kind == "BOT_JOB_CHANGE_REFERRAL" else None
    save(conn, ctx.tenant_id, ctx.sender["id"], lead_id, inbound, res, referral)
    if kind == "BOT_OOO":
        when = res["return_date"]
        resume = (datetime(when.year, when.month, when.day, 14, 0, tzinfo=timezone.utc) + timedelta(days=OOO_EXTRA_DAYS)
                  if when else now + timedelta(days=ooo.FALLBACK_DAYS))
        conn.execute("UPDATE leads SET next_send_at_utc = greatest(coalesce(next_send_at_utc, %s), %s) "
                     "WHERE id = %s AND status = %s", (resume, resume, lead_id, statuses.CONTACTED))
        return "OOO_RESCHEDULED"
    if kind == "BOT_CHALLENGE":
        conn.execute("UPDATE leads SET status = %s, next_send_at_utc = NULL, updated_at = now() WHERE id = %s AND status = %s",
                     (statuses.CHALLENGE_SKIPPED, lead_id, statuses.CONTACTED))
    elif kind == "BOT_JOB_CHANGE_REFERRAL":
        approval_loop.stop_followups(conn, lead_id, statuses.PAUSED_REFERRAL)
    return kind
