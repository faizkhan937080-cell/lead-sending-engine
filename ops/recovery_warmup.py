"""Recovery + warm-up runner (X15, L9, X14). One job: one scheduled pass of both, off the DB clock.

1. engine.recovery.reconcile: settle rows stuck in SENDING (IMAP lookup, no DB session open).
2. engine.warmup.warm_tick (30-min micro-tick, PR #38): only while GLOBAL_SEND_ENABLED is on and DRY_RUN is off. The round runs in
   one short DB session and only QUEUES the messages; the SMTP sends happen after the session is closed.
"""
import os
import random
import smtplib
import time
from datetime import datetime, timezone

from analytics import ml_capture
from core.logger import fail, get_logger
from db.connection import connect
from engine import dispatch, ops_events, health_pause, placement_probe, recovery, warmup, warmup_reply
from engine.jitter import Jitter
from engine.session import session
from safety.kill_switch import is_global_send_enabled, read_flag
from senders import sender_state

log = get_logger("ops.recovery_warmup")


def _placement_step(connect_fn, tenant_id, now, key, env, imap_factory, rng, jitter):
    """Read where peer warm-up mail landed (IMAP, no DB open), store it, queue replies, auto-pause breaches."""
    with session(connect_fn, tenant_id) as conn:
        ids = [r[0] for r in conn.execute("SELECT id FROM sender_accounts WHERE status = ANY(%s) "
                                          "AND tenant_id = %s ORDER BY id", (list(health_pause.WATCHED), tenant_id))]
        receivers = [sender_state.load_sender(conn, i) for i in ids]
    seen, failed = placement_probe.collect(receivers, key, env, imap_factory, jitter)
    with session(connect_fn, tenant_id) as conn:
        new, queued = placement_probe.record(conn, seen, now, rng, tenant_id)
        paused = health_pause.sweep(conn, now, tenant_id)
        ops_events.emit(conn, "recovery_warmup", "placement_scan", new, tenant_id=tenant_id)
        for sender_id in paused:
            ops_events.emit(conn, "recovery_warmup", "auto_paused", 1, sender_id, tenant_id)
    return {"new": new, "replies_queued": queued, "failed": failed, "paused": len(paused)}


def _send_all(queued, key, smtp_factory, jitter):
    """SMTP only, no DB session open; a jitter pause before each new mailbox login. (failed count, sent reply rows)."""
    failed, last, sent_rows = 0, None, []
    for sender, msg, row_id in queued:
        if sender["id"] != last:
            jitter.wait()
            last = sender["id"]
        outcome, _ = dispatch.smtp_send(sender, sender_state.password_of(sender, key), msg, smtp_factory)
        failed += outcome != "sent"
        if outcome == "sent" and row_id:
            sent_rows.append((row_id, msg["Message-ID"]))
    return failed, sent_rows


def run(connect_fn, tenant_id="agency_self", *, now=None, key=None, env=None, smtp_factory=smtplib.SMTP,
        imap_factory=None, rng=None, sleep=time.sleep):
    now, rng = now or datetime.now(timezone.utc), rng or random.Random()
    jitter = Jitter(sleep, rng)
    out = {"recovery": recovery.reconcile(connect_fn, tenant_id, now, imap_factory=imap_factory, key=key, rng=rng)}
    out["placement"] = _placement_step(connect_fn, tenant_id, now, key, env, imap_factory, rng, jitter)
    queued = []
    with session(connect_fn, tenant_id) as conn:
        if not is_global_send_enabled(conn) or read_flag(conn, "DRY_RUN", True):
            out["warmup"] = "skipped_sending_off"
            return out
        done = warmup.warm_tick(conn, lambda sender, msg: queued.append((sender, msg, None)), now, rng, env,
                                tenant_id)
        for row_id, sid, to, mid, subject, kind, root in warmup_reply.due(conn, now, tenant_id):   # own queue: no daily lock
            sender = sender_state.load_sender(conn, sid)
            queued.append((sender, warmup_reply.build_reply(sender, to, mid, subject, rng, env, kind, root), row_id))
    queued.sort(key=lambda q: q[0]["id"])
    failed, sent_rows = _send_all(queued, key, smtp_factory, jitter)
    with session(connect_fn, tenant_id) as conn:
        followups = warmup_reply.mark_sent(conn, sent_rows, now, rng, tenant_id)
        ops_events.emit(conn, "recovery_warmup", "warmup_round", done.get("sent", 0) - failed, tenant_id=tenant_id)
        ops_events.emit(conn, "recovery_warmup", "replies_sent", len(sent_rows), tenant_id=tenant_id)
        ops_events.emit(conn, "recovery_warmup", "followups_queued", followups, tenant_id=tenant_id)
    out["warmup"] = {**done, "failed": failed, "replies": len(sent_rows)}
    return out


TICK_LOCK = 72_380_342                                  # PR #42: one tick at a time (Cloudflare trigger + backup cron)


def main(env=None, connect_fn=connect):
    env = os.environ if env is None else env
    try:
        with connect_fn() as lock:                       # session lock, released when this connection closes
            if not lock.execute("SELECT pg_try_advisory_lock(%s)", (TICK_LOCK,)).fetchone()[0]:
                log.info("another warm-up tick is running; skipped")
                return 0
            out = run(connect_fn, env.get("TENANT_ID", "agency_self"), key=env.get("FERNET_MASTER_KEY"), env=env)
    except Exception as exc:
        fail("ops.recovery_warmup", exc)
        return 1
    ml_capture.safe_sweep(connect_fn, env.get("TENANT_ID", "agency_self"), env)
    log.info("recovery and warm-up done", recovered=sum(out["recovery"].values()),
             warmed=out["warmup"].get("sent", 0) if isinstance(out["warmup"], dict) else 0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
