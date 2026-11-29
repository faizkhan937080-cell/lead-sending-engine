"""Warm-up (L9, X14). One job: private peer warm-up + always-on 1:1 warm-up between OUR mailboxes.

New senders spend 14-21 days exchanging short natural emails with other senders in the same
geo_pool. Every warm-up email carries X-Warmup-Token = HMAC(WARMUP_HMAC_KEY, Message-ID) so our
own inbox logic can recognise it and never treat it as a lead reply. After warm-up, ACTIVE senders
keep a small 1:1 exchange going every day. send_fn(sender_dict, message) does the SMTP.
"""
import hashlib
import hmac
import os
import random
from datetime import timezone

from copy_engine.mime_builder import build_message, new_message_id
from engine import seed_test
from senders.sender_state import load_sender

MIN_DAYS, MAX_DAYS = 14, 21
ALWAYS_ON_PER_DAY = 2
TOKEN_HEADER = "X-Warmup-Token"
SUBJECTS = ("quick question", "notes from today", "{checking in|following up}", "{this week|next week}")
BODIES = (
    "Hi,\n\n{Thanks for the update earlier|Appreciate the quick reply}. I read through it and "
    "{it all makes sense|the plan looks fine to me}. Let me know {if anything changes|when you have a "
    "minute} and we can pick it up from there.\n\nThanks",
    "Hello,\n\n{Just confirming|Quick note to confirm} that I received the {file|details} you sent. "
    "{No changes needed|Everything looks right} from my side, so we can {go ahead|keep going} whenever "
    "you are ready.\n\nBest",
)


def _key(env=None):
    key = (os.environ if env is None else env).get("WARMUP_HMAC_KEY")
    if not key:
        raise RuntimeError("WARMUP_HMAC_KEY is not set")
    return key.encode()


def warmup_token(message_id, env=None):
    return hmac.new(_key(env), message_id.encode(), hashlib.sha256).hexdigest()[:32]


def is_warmup_message(message_id, token, env=None):
    """X14: True only for a token we made ourselves (constant-time compare)."""
    return bool(token) and hmac.compare_digest(warmup_token(message_id, env), str(token))


def daily_volume(warmup_day):
    """Peer emails to send today: starts at 2, grows by one a day, never above 20."""
    return min(2 + max(int(warmup_day), 0), 20)


def should_graduate(warmup_day, spam_count, tests):
    """Day 14-20: leave warm-up if recent seed tests are healthy. Day 21: always."""
    if warmup_day >= MAX_DAYS:
        return True
    return warmup_day >= MIN_DAYS and (tests < 3 or spam_count / tests < 0.4)


def peers_for(senders):
    """[(from, to)] one outgoing pair per sender, to the next sender in the same geo_pool."""
    pairs, pools = [], {}
    for s in sorted(senders, key=lambda s: s["id"]):
        pools.setdefault(s["geo_pool"], []).append(s)
    for members in pools.values():
        if len(members) > 1:
            pairs += [(m, members[(i + 1) % len(members)]) for i, m in enumerate(members)]
    return pairs


def build_warm_message(sender, peer, rng, env=None):
    from copy_engine.spintax import render
    mid = new_message_id(sender["email"])
    subject, body = render(rng.choice(SUBJECTS), {}, rng.random()), render(rng.choice(BODIES), {}, rng.random())
    return build_message(sender["email"], sender["display_name"], peer["email"], subject,
                         f"{body}\n{(sender['display_name'] or '').split(' ')[0]}", mid,
                         extra_headers={TOKEN_HEADER: warmup_token(mid, env)})


def warm_round(conn, send_fn, now, rng=None, env=None, tenant_id=None):
    """One day of warm-up for every WARMUP/INCUBATION/ACTIVE sender; returns counts."""
    rng, done = rng or random.Random(), {"sent": 0, "graduated": 0}
    today = now.astimezone(timezone.utc).date()
    rows = conn.execute(
        "SELECT id FROM sender_accounts WHERE status IN ('INCUBATION', 'WARMUP', 'ACTIVE') "
        "AND (last_warmup_utc_date IS NULL OR last_warmup_utc_date < %s) "
        "AND (%s::text IS NULL OR tenant_id = %s) ORDER BY id", (today, tenant_id, tenant_id)).fetchall()
    senders = [load_sender(conn, r[0]) for r in rows]
    for sender, peer in peers_for(senders):
        warming = sender["status"] != "ACTIVE"
        for _ in range(daily_volume(sender["warmup_day"]) if warming else ALWAYS_ON_PER_DAY):
            send_fn(sender, build_warm_message(sender, peer, rng, env))
            done["sent"] += 1
        if warming:
            day = sender["warmup_day"] + 1
            spam, tests = seed_test.spam_share(conn, sender["id"])
            status = "ACTIVE" if should_graduate(day, spam, tests) else "WARMUP"
            done["graduated"] += status == "ACTIVE"
            conn.execute("UPDATE sender_accounts SET warmup_day = %s, status = %s, updated_at = now() "
                         "WHERE id = %s", (day, status, sender["id"]))
        conn.execute("UPDATE sender_accounts SET last_warmup_utc_date = %s WHERE id = %s",
                     (today, sender["id"]))
    return done
