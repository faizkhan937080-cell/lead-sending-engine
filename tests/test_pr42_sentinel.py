"""PR #42: runtime Risk Shield (system_risk_alerts), v_live_senders and the cold vs warm-up telemetry split."""
from datetime import datetime, timezone

import pytest

from ops import risk_alerts, risk_sentinel, sheet_mirror
from tests.helpers import add_sender

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


def keys(pg):
    return {k for k, *_ in risk_alerts.open_alerts(pg, "agency_self")}


def fresh_heartbeats(pg):
    pg.execute("INSERT INTO ops_events (workflow, kind, n) VALUES ('recovery_warmup', 'warmup_round', 3)")
    pg.execute("INSERT INTO dashboard_daily_rollups (rollup_date_utc, metrics_json) VALUES (current_date, '{}')")


def test_a_stalled_runner_opens_critical_alerts_and_they_auto_resolve(pg):
    new, opened, _ = risk_sentinel.sweep(pg)
    assert {"cron:recovery_warmup", "cron:rollup_mirror"} <= keys(pg) and len(new) == 2
    again, _, _ = risk_sentinel.sweep(pg)
    assert again == []                                             # same alert is refreshed, never pushed twice
    fresh_heartbeats(pg)
    _, _, closed = risk_sentinel.sweep(pg)
    assert closed == 2 and keys(pg) == set()


def test_stuck_queue_auth_pause_and_auto_pause_spike(pg):
    fresh_heartbeats(pg)
    a = add_sender(pg, "a@gmail.com", status="AUTH_PAUSED")
    pg.execute("INSERT INTO warmup_reply_queue (replier_sender_id, to_email, orig_message_id, orig_subject, reply_after) "
               "VALUES (%s, 'x@y.example', '<q>', 's', now() - interval '3 hours')", (a,))
    for _ in range(2):
        pg.execute("INSERT INTO admin_audit_log (actor_email, action, target_id) VALUES ('system', 'AUTO_PAUSE', '1')")
    risk_sentinel.sweep(pg)
    rows = {k: (sev, cat) for k, sev, cat, _ in risk_alerts.open_alerts(pg, "agency_self")}
    assert rows["queue:warmup_reply"] == ("WARN", "QUEUE_STUCK")
    assert rows["auth:paused"] == ("CRITICAL", "AUTH_SPIKE") and rows["auth:auto_pause_spike"][0] == "CRITICAL"


def test_mirror_export_drift_is_flagged(pg):
    fresh_heartbeats(pg)
    pg.execute("UPDATE dashboard_daily_rollups SET metrics_json = jsonb_build_object('mirror_exported_at', (now() - interval '5 hours')::text)")
    risk_sentinel.sweep(pg)
    assert "mirror:export" in keys(pg)


def test_smoke_fail_and_pass(pg):
    assert risk_sentinel.smoke(pg, "agency_self", "gemini_model_404") is True
    assert risk_alerts.open_alerts(pg, "agency_self")[0][2] == "MODEL_404"
    risk_sentinel.smoke(pg, "agency_self")
    assert keys(pg) == set()


def test_alert_text_refuses_pii_and_secrets(pg):
    with pytest.raises(risk_alerts.UnsafeAlert):
        risk_alerts.raise_alert(pg, "agency_self", "k", "WARN", "CODE_RISK", "lead jane@acme.com bounced")
    with pytest.raises(risk_alerts.UnsafeAlert):
        risk_alerts.raise_alert(pg, "agency_self", "k", "WARN", "CODE_RISK", "key " + "sk-" + "ant-abc")


def test_v_live_senders_hides_removed_mailboxes(pg):
    add_sender(pg, "live@gmail.com", status="WARMUP")
    add_sender(pg, "gone@gmail.com", status="REMOVED")
    rows = [r[0] for r in pg.execute("SELECT email FROM v_live_senders").fetchall()]
    assert rows == ["live@gmail.com"]


def test_mirror_keeps_cold_and_warmup_apart_and_has_room_for_every_column():
    m = {"emails_sent_today": 0, "warmup_sent_today": 7, "warmup_replies_today": 3, "emails_sent_last_60m": 0, "avg_gap_seconds": None,
         "leads_still_due": 0, "eta_completion_ist": None, "country_split": {}, "industry_breakdown": {},
         "replies": {"approvals_pending": 0, "approvals_overdue": 0, "opt_outs_today": 0, "by_intent_today": {}}}
    rows = dict((r[0], r[1]) for r in sheet_mirror.overview(m, NOW)[1:])
    assert rows["Cold Sent Today"] == 0 and rows["Warm-Up Sent Today"] == 7 and rows["Peer Replies Today"] == 3
    assert sheet_mirror.COLS >= len(sheet_mirror.mailbox_rows([])[0]) == 12
