"""Rollup + mirror (SD17, SD18, SD20, OS4). One job: refresh dashboard_daily_rollups, then export the mirror.

refresh_rollup  Copy_Brain rebuild + traffic + mailboxes + replies + problems -> ONE atomic upsert (SD17)
run             refresh, then (after the DB session is closed) the single-call Sheet export (SD20)
attach          OS4: refresh the rollup whenever the watcher announces a processed batch
"""
import os
import sys
from datetime import datetime, timezone

from analytics import copy_brain, health_metrics, ml_capture, traffic, warmup_stats
from core.logger import fail, get_logger
from db.connection import connect
from engine.session import session
from ops import event_bus, health_probes, risk_sentinel, sheet_mirror
from psycopg.types.json import Jsonb
from safety.kill_switch import read_flag

log = get_logger("ops.rollup_and_mirror")
EVENT = "inbound_processed"
_UPSERT = ("INSERT INTO dashboard_daily_rollups (rollup_date_utc, tenant_id, metrics_json, cold_sent_today, warmup_sent_today, "
           "warmup_replies_today) VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (rollup_date_utc, tenant_id) DO UPDATE SET "
           "metrics_json = EXCLUDED.metrics_json, cold_sent_today = EXCLUDED.cold_sent_today, warmup_sent_today = "
           "EXCLUDED.warmup_sent_today, warmup_replies_today = EXCLUDED.warmup_replies_today, updated_at = now()")
_EXPORTED = ("UPDATE dashboard_daily_rollups SET metrics_json = metrics_json || jsonb_build_object('mirror_exported_at', %s::text) "
             "WHERE rollup_date_utc = %s AND tenant_id = %s")


def compute(conn, tenant_id, now):
    copy_brain.refresh(conn, tenant_id)
    m = traffic.metrics(conn, now, read_flag(conn, "APPROVAL_MODE", True))
    boxes, rep = health_metrics.mailboxes(conn, now), health_metrics.replies(conn, now)
    m.update(mailboxes=boxes, replies=rep, copy_brain=copy_brain.by_angle(conn, tenant_id),
             problems=health_metrics.problems(conn, boxes, rep),
             sending_enabled=read_flag(conn, "GLOBAL_SEND_ENABLED", False))
    wu = warmup_stats.today(conn, now.date(), tenant_id).values()     # PR #42: warm-up never mixes with cold sends
    m.update(warmup_sent_today=sum(v["warmup_sent"] for v in wu), warmup_replies_today=sum(v["peer_replies"] for v in wu))
    return m


def refresh_rollup(connect_fn, tenant_id, now, probes=None):
    with session(connect_fn, tenant_id) as conn:
        metrics = compute(conn, tenant_id, now)
        metrics.update(probes or {})
        conn.execute(_UPSERT, (now.date(), tenant_id, Jsonb(metrics), int(metrics["emails_sent_today"]),
                               metrics["warmup_sent_today"], metrics["warmup_replies_today"]))
    return metrics


def run(connect_fn, spreadsheet, tenant_id="agency_self", now_fn=None, probes=None):
    now = (now_fn or (lambda: datetime.now(timezone.utc)))()
    metrics = refresh_rollup(connect_fn, tenant_id, now, probes)
    calls = sheet_mirror.export(spreadsheet, sheet_mirror.build_tabs(metrics, now)) if spreadsheet else 0
    if calls:
        with session(connect_fn, tenant_id) as conn:
            conn.execute(_EXPORTED, (now.isoformat(), now.date(), tenant_id))
    return {"rollup": True, "sheet_calls": calls, "problems": len(metrics["problems"])}


def attach(connect_fn, tenant_id="agency_self", now_fn=None):
    """OS4: subscribe; returns the handler (pass it to event_bus.unsubscribe to detach)."""
    def handler(event, payload):
        refresh_rollup(connect_fn, tenant_id, (now_fn or (lambda: datetime.now(timezone.utc)))())
    return event_bus.subscribe(EVENT, handler)


def main(env=None, connect_fn=connect, spreadsheet=None):
    env = os.environ if env is None else env
    try:
        if spreadsheet is None and env.get("SENDING_MIRROR_SHEET_ID"):
            from adapters.google_drive import open_spreadsheet
            spreadsheet = open_spreadsheet(env, "SENDING_MIRROR_SHEET_ID")
        out = run(connect_fn, spreadsheet, env.get("TENANT_ID", "agency_self"), probes=health_probes.probe(env))
    except Exception as exc:
        fail("ops.rollup_and_mirror", exc)
        return 1
    ml_capture.safe_sweep(connect_fn, env.get("TENANT_ID", "agency_self"), env)
    risk_sentinel.main([], env, connect_fn)                      # PR #42: never fails the rollup itself
    log.info("rollup done", **out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
