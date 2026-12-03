"""PR #32: REMOVED mailboxes are ignored everywhere; one failing reply never blocks another mailbox; worker-side ntfy fact."""
from datetime import datetime, timedelta, timezone

from engine import health_pause, warmup, warmup_reply
from ops import dashboard_commands, health_probes
from psycopg.types.json import Jsonb
from tests.helpers import Tracker, add_sender

NOW = datetime(2026, 12, 4, 6, 0, tzinfo=timezone.utc)


def _remove(pg, sid):
    pg.execute("UPDATE sender_accounts SET status = 'REMOVED', daily_limit = 0, sender_credentials_enc = 'gAAAAA-removed-mailbox' WHERE id = %s", (sid,))


def test_removed_mailbox_is_never_picked_for_warmup_or_health_watch(pg):
    keep, gone = add_sender(pg, "keep@gmail.com", status="WARMUP"), add_sender(pg, "gone@gmail.com", status="WARMUP")
    _remove(pg, gone)
    ids = [r[0] for r in pg.execute("SELECT id FROM sender_accounts WHERE status IN ('INCUBATION', 'WARMUP', 'ACTIVE')").fetchall()]
    assert ids == [keep]
    assert "REMOVED" not in health_pause.WATCHED


def test_removed_mailbox_replies_are_not_due(pg):
    gone = add_sender(pg, "gone@gmail.com", status="WARMUP")
    pg.execute("INSERT INTO warmup_reply_queue (replier_sender_id, to_email, orig_message_id, orig_subject, reply_after) VALUES (%s, 'peer@gmail.com', '<m1>', 'hi', %s)",
               (gone, NOW - timedelta(hours=1)))
    assert len(warmup_reply.due(pg, NOW)) == 1
    _remove(pg, gone)
    assert warmup_reply.due(pg, NOW) == []


def test_one_failing_reply_does_not_block_the_other_mailbox(pg):
    for sender in ("yashvi", "joni"):
        pg.execute("INSERT INTO dashboard_commands (command, action_uuid, payload_json, actor_email) VALUES ('SEND_REPLY', gen_random_uuid(), %s, 'o@example.com')", (Jsonb({"sender": sender}),))
    seen = []

    def handler(cmd, tenant, payload, env, cf):
        seen.append(payload["sender"])
        if payload["sender"] == "yashvi":
            raise RuntimeError("smtp down")
        return "SENT"

    assert dashboard_commands.run(Tracker(pg), handler=handler) == {"done": 1, "failed": 1}
    assert seen == ["yashvi", "joni"]
    assert dict(pg.execute("SELECT payload_json->>'sender', status FROM dashboard_commands").fetchall()) == {"yashvi": "FAILED", "joni": "DONE"}


def test_probe_reports_whether_the_workers_have_a_phone_alert_target():
    base = {"EXPECTED_SAFETY_GUARD_SHA256": "x"}
    assert health_probes.probe(base, drive=object())["ntfy_ok"] is False
    assert health_probes.probe({**base, "NTFY_TOPIC": "a" * 24}, drive=object())["ntfy_ok"] is True
    assert health_probes.probe({**base, "NTFY_TOPIC_URL": "https://ntfy.sh/abc123"}, drive=object())["ntfy_ok"] is True
