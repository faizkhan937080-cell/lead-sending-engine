"""Walking-skeleton sender (L7, L8, R1, R2, E5, MA3, SD7, OS4). One job: mail due leads, safely.

One mailbox per run. Per lead: gates -> copy (3 stages) -> gap -> [kill-switch check + write-ahead
lock] -> SMTP -> record. DB sessions are short and never open during SMTP or sleeps. DRY_RUN
sends and writes nothing. The run stops before the 25 minute budget (R1).
"""
import random
import smtplib
import time
from collections import Counter
from datetime import datetime, timezone

from analytics import copy_brain
from copy_engine import subseq
from core.logger import get_logger
from engine import dispatch, double_lock, outbox, selector
from engine.prepare import prepare
from engine.session import session
from safety.kill_switch import read_flag
from senders import sender_state

MAX_RUN_SECONDS = 1500
GAP_RANGE_S = (180, 480)         # L8: 3-8 minutes between sends
PRE_SEND_HOOK = None             # OS4: callable(lead, draft) -> False to skip this email
log = get_logger("engine.sender")


def _utcnow():
    return datetime.now(timezone.utc)


def run_sender(connect_fn, sender_id, tenant_id="agency_self", *, smtp_factory=smtplib.SMTP,
               clock=time.monotonic, sleep=time.sleep, rng=None, now_fn=_utcnow, env=None,
               pre_send_hook=None, append_fn=None, enforce_window=True, studies=None, key=None,
               notifier=None):
    rng, hook, start, counts = rng or random.Random(), pre_send_hook or PRE_SEND_HOOK, clock(), Counter()
    with session(connect_fn, tenant_id) as conn:
        sender = sender_state.load_sender(conn, sender_id)
        if double_lock.mailbox_reason(sender):
            return {"stopped": double_lock.mailbox_reason(sender)}
        dry, approval = read_flag(conn, "DRY_RUN", True), read_flag(conn, "APPROVAL_MODE", True)
        used = sender_state.sent_today(conn, sender_id, now_fn().date())
        leads = selector.select_candidates(conn, tenant_id, sender_id, approval, now_fn())
        chooser = copy_brain.make_chooser(copy_brain.by_angle(conn, tenant_id))   # B6, once per run
    limit, password = sender_state.effective_limit(sender), sender_state.password_of(sender, key)
    for lead in leads:
        if clock() - start >= MAX_RUN_SECONDS:
            counts["stopped"] = "budget"
            break
        if used >= limit:
            counts["stopped"] = "daily_limit"
            break
        touch = subseq.touch_of(lead)
        with session(connect_fn, tenant_id) as conn:
            reason, ready = prepare(conn, tenant_id, sender, lead, now_fn(), dry=dry, hook=hook,
                                    studies=studies, env=env, enforce_window=enforce_window, chooser=chooser)
        if ready is None:
            counts[reason] += 1
            continue
        draft, msg, mid, parents = ready
        gap = rng.uniform(*GAP_RANGE_S) if counts["sent"] else 0
        if clock() - start + gap >= MAX_RUN_SECONDS:
            counts["stopped"] = "budget"                      # R1: leave before time runs out
            break
        sleep(gap)
        with session(connect_fn, tenant_id) as conn:          # SD7: immediately before SMTP
            blocked = double_lock.check(conn, sender_id, lead)      # PR #25: flags + lead + mailbox, live
            if blocked:
                counts["stopped"] = blocked
                break
            row_id = outbox.write_ahead(conn, tenant_id, lead["id"], sender_id, touch, draft, mid,
                                        now_fn().date(), parents[-1] if parents else None)
            if row_id is None:
                counts["already_exists"] += 1
                if subseq.active(lead):                # SD12: that step is already out or locked: move on
                    outbox.advance_subsequence(conn, lead["id"], subseq.next_due(lead, now_fn()))
                continue
            sender_state.bump_count(conn, sender_id)
        outcome, _ = dispatch.smtp_send(sender, password, msg, smtp_factory)
        with session(connect_fn, tenant_id) as conn:
            stop = dispatch.record(conn, outcome, sender, lead, row_id, touch, now_fn(), rng, counts,
                                   env, notifier)
        if outcome == "sent":
            used += 1
            if not sender["auto_saves_sent"] and append_fn:   # E5: Zoho/custom need an IMAP APPEND
                append_fn(sender, msg.as_bytes())
        if stop:
            counts["stopped"] = stop
            break
    log.info("run finished", **{k: v for k, v in counts.items() if isinstance(v, int)})
    return dict(counts)
