"""Warm-up (L9, X14, PR #38). One job: private peer warm-up + always-on 1:1 warm-up between OUR mailboxes.

New senders spend at least 14 days exchanging short natural emails with other senders in the same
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
from engine import graduation, warmup_plan, warmup_text
from senders.sender_state import load_sender

ALWAYS_ON_PER_DAY = 2
TOKEN_HEADER = "X-Warmup-Token"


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


def peers_for(senders):
    """[(from, to)] one outgoing pair per sender, to the next sender in the same geo_pool."""
    pairs, pools = [], {}
    for s in sorted(senders, key=lambda s: s["id"]):
        pools.setdefault(s["geo_pool"], []).append(s)
    for members in pools.values():
        if len(members) > 1:
            pairs += [(m, members[(i + 1) % len(members)]) for i, m in enumerate(members)]
    return pairs


def build_warm_message(sender, peer, rng, env=None, used=None):
    mid = new_message_id(sender["email"])
    subject, body = warmup_text.compose(rng, sender["display_name"], peer["display_name"], used)
    return build_message(sender["email"], sender["display_name"], peer["email"], subject, body, mid,
                         extra_headers={TOKEN_HEADER: warmup_token(mid, env)})


def warm_tick(conn, send_fn, now, rng=None, env=None, tenant_id="agency_self"):
    """One 30-minute micro-tick (WU2): each mailbox sends 1-2 fresh mails to a peer, paced over the day.

    The first tick of a UTC day opens the day (warmup_day + 1, graduation check) unless the mailbox has recent
    spam: then it holds the day, sends the minimum and the reply/rescue work goes first.
    """
    rng, done = rng or random.Random(), {"sent": 0, "graduated": 0, "held": 0}
    today = now.astimezone(timezone.utc).date()
    rows = conn.execute("SELECT id FROM sender_accounts WHERE status IN ('INCUBATION', 'WARMUP', 'ACTIVE') "
                        "AND tenant_id = %s ORDER BY id", (tenant_id,)).fetchall()
    senders = [load_sender(conn, r[0]) for r in rows]
    pools = {}
    for s in senders:
        pools.setdefault(s["geo_pool"], []).append(s)
    used = set()
    for sender in senders:
        peers = [p for p in pools[sender["geo_pool"]] if p["id"] != sender["id"]]
        if not peers:
            continue
        held = warmup_plan.recent_spam(conn, sender["id"], now) and sender["status"] != "ACTIVE"
        done["held"] += held
        if held:
            warmup_plan.note_throttle(conn, tenant_id, sender["id"], now)
        opened = conn.execute("SELECT last_warmup_utc_date IS DISTINCT FROM %s FROM sender_accounts WHERE id = %s",
                              (today, sender["id"])).fetchone()[0]
        if opened:
            _open_day(conn, sender, today, held, done)
        if not warmup_plan.in_window(now):
            continue
        day = max(int(sender["warmup_day"]), 1) + (0 if not opened or held or sender["status"] == "ACTIVE" else 1)
        target = (ALWAYS_ON_PER_DAY if sender["status"] == "ACTIVE" else warmup_plan.recovery_target(sender["id"], today) if held
                  else warmup_plan.daily_target(day, sender["id"], today))
        per_peer, total = warmup_plan.todays_counts(conn, sender["id"], today, tenant_id)
        for _ in range(warmup_plan.tick_quota(rng, target, total, now)):
            open_peers = [p for p in peers if per_peer.get(p["id"], 0) < warmup_plan.pair_cap(sender["id"], p["id"], today)]
            if not open_peers:
                break
            peer = min(open_peers, key=lambda p: (per_peer.get(p["id"], 0), rng.random()))
            send_fn(sender, build_warm_message(sender, peer, rng, env, used))
            per_peer[peer["id"]] = per_peer.get(peer["id"], 0) + 1
            warmup_plan.record(conn, tenant_id, sender["id"], peer["id"], "FRESH", today)
            done["sent"] += 1
    return done


def _open_day(conn, sender, today, held, done):
    """First tick of a UTC day: day counter, graduation, date stamp."""
    if sender["status"] != "ACTIVE" and not held:
        day = sender["warmup_day"] + 1
        status = "ACTIVE" if graduation.passes(conn, sender["id"], day) else "WARMUP"
        done["graduated"] += status == "ACTIVE"
        conn.execute("UPDATE sender_accounts SET warmup_day = %s, status = %s, "
                     "verified_placement_pass = (%s = 'ACTIVE'), updated_at = now() WHERE id = %s",
                     (day, status, status, sender["id"]))
    elif sender["status"] != "ACTIVE":                 # PR #50: a held day still counts as a day; no graduation while held
        conn.execute("UPDATE sender_accounts SET warmup_day = warmup_day + 1, updated_at = now() WHERE id = %s",
                     (sender["id"],))
    conn.execute("UPDATE sender_accounts SET last_warmup_utc_date = %s WHERE id = %s", (today, sender["id"]))
