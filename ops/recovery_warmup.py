"""Recovery + warm-up runner (X15, L9, X14). One job: one scheduled pass of both, off the DB clock.

1. engine.recovery.reconcile: settle rows stuck in SENDING (IMAP lookup, no DB session open).
2. engine.warmup.warm_round: only while GLOBAL_SEND_ENABLED is on and DRY_RUN is off. The round runs in
   one short DB session and only QUEUES the messages; the SMTP sends happen after the session is closed.
"""
import os
import smtplib
from datetime import datetime, timezone

from core.logger import fail, get_logger
from db.connection import connect
from engine import dispatch, health_pause, placement_probe, recovery, warmup
from engine.session import session
from safety.kill_switch import is_global_send_enabled, read_flag
from senders import sender_state

log = get_logger("ops.recovery_warmup")


def _placement_step(connect_fn, tenant_id, now, key, env, imap_factory):
    """PR #22: read where peer warm-up mail landed (IMAP, no DB open), store it, then auto-pause breaches."""
    with session(connect_fn, tenant_id) as conn:
        ids = [r[0] for r in conn.execute("SELECT id FROM sender_accounts WHERE status = ANY(%s) "
                                          "AND tenant_id = %s ORDER BY id", (list(health_pause.WATCHED), tenant_id))]
        receivers = [sender_state.load_sender(conn, i) for i in ids]
    seen, failed = placement_probe.collect(receivers, key, env, imap_factory)
    with session(connect_fn, tenant_id) as conn:
        new = placement_probe.record(conn, seen, tenant_id)
        paused = health_pause.sweep(conn, now, tenant_id)
    return {"new": new, "failed": failed, "paused": len(paused)}


def run(connect_fn, tenant_id="agency_self", *, now=None, key=None, env=None, smtp_factory=smtplib.SMTP,
        imap_factory=None, rng=None):
    now = now or datetime.now(timezone.utc)
    out = {"recovery": recovery.reconcile(connect_fn, tenant_id, now, imap_factory=imap_factory, key=key, rng=rng)}
    out["placement"] = _placement_step(connect_fn, tenant_id, now, key, env, imap_factory)
    queued = []
    with session(connect_fn, tenant_id) as conn:
        if not is_global_send_enabled(conn) or read_flag(conn, "DRY_RUN", True):
            out["warmup"] = "skipped_sending_off"
            return out
        done = warmup.warm_round(conn, lambda sender, msg: queued.append((sender, msg)), now, rng, env, tenant_id)
    failed = 0
    for sender, msg in queued:                                   # SMTP only, no DB session open
        outcome, _ = dispatch.smtp_send(sender, sender_state.password_of(sender, key), msg, smtp_factory)
        failed += outcome != "sent"
    out["warmup"] = {**done, "failed": failed}
    return out


def main(env=None, connect_fn=connect):
    env = os.environ if env is None else env
    try:
        out = run(connect_fn, env.get("TENANT_ID", "agency_self"), key=env.get("FERNET_MASTER_KEY"), env=env)
    except Exception as exc:
        fail("ops.recovery_warmup", exc)
        return 1
    log.info("recovery and warm-up done", recovered=sum(out["recovery"].values()),
             warmed=out["warmup"].get("sent", 0) if isinstance(out["warmup"], dict) else 0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
