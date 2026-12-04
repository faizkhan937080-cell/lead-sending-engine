"""PR #38 (WU1/WU2): IMAP read/star/rescue, telemetry and the chained workflow."""
from datetime import timedelta

from analytics import warmup_stats
from engine import placement_probe, warmup_plan
from ops import sheet_mirror
from tests.imap_fake import FakeImap
from tests.test_placement_probe import raw
from tests.test_pr38_warmup import DAY, ENV, HERE, pool


def test_wu1_imap_marks_read_stars_some_and_rescues_spam_into_inbox():
    inbox_mail = [raw("a@gmail.com") for _ in range(40)]
    fake = FakeImap()
    for uid, m in enumerate(inbox_mail, 1):
        fake.add("INBOX", uid, m)
    fake.add("[Gmail]/Spam", 1, raw("b@gmail.com"))
    box = placement_probe.ImapBox(fake, "gmail")
    hits = placement_probe.scan_box(box, ENV)
    flags = fake.flags
    assert all("Seen" in flags[("INBOX", u)] for u in range(1, 41))
    starred = sum("Flagged" in flags[("INBOX", u)] for u in range(1, 41))
    assert 5 <= starred <= 25                                     # roughly 35%, never all or none
    assert any(h["rescued"] for h in hits) and len(fake.folders["INBOX"]) == 41 and fake.folders["[Gmail]/Spam"] == []


def test_wu1_telemetry_counts_fresh_replies_pending_and_rescues_today(pg):
    a, b = pool(pg, 2, day=2)
    today = DAY.date()
    for kind in ("FRESH", "FRESH", "REPLY", "FOLLOWUP"):
        warmup_plan.record(pg, "agency_self", a, b, kind, today)
    pg.execute("INSERT INTO warmup_reply_queue (replier_sender_id, to_email, orig_message_id, orig_subject, reply_after) "
               "VALUES (%s, 'x@y.example', '<q1>', 's', now())", (a,))
    pg.execute("INSERT INTO ops_events (workflow, kind, sender_id, n, created_at_utc) VALUES ('recovery_warmup', 'spam_rescued', %s, 1, %s)",
               (a, DAY + timedelta(hours=3)))
    assert warmup_stats.today(pg, today)[a] == {"warmup_sent": 2, "peer_replies": 2, "pending_queue": 1, "spam_rescues": 1}
    rows = sheet_mirror.mailbox_rows([{"sender": "s", "status": "WARMUP", "provider": "gmail", "pool": "US", "sent_today": 0,
                                       "daily_cap": 5, "warmup_day": 2, "bounce_rate_14d_pct": 0, "warmup_sent": 2,
                                       "peer_replies": 2, "pending_queue": 1, "spam_rescues": 1}])
    assert rows[0][-4:] == ["Warm-Up Sent Today", "Peer Replies Sent Today", "Pending Reply Queue", "Spam Rescues"]
    assert rows[1][-4:] == [2, 2, 1, 1]


def test_wu2_the_workflow_runs_one_tick_and_never_chains_itself_or_touches_the_send_switches():
    t = (HERE / ".github" / "workflows" / "recovery_warmup.yml").read_text()
    assert "python -m ops.recovery_warmup" in t and "timeout-minutes: 35" in t and "*/30 * * * *" in t
    assert "gh workflow run" not in t and "actions: write" not in t and "seq 1 10" not in t       # PR #42: no zombie loop
    assert "vars.ENABLE_WARMUP_RECOVERY == 'true'" in t and "GLOBAL_SEND_ENABLED:" not in t and "DRY_RUN:" not in t
    assert "group: recovery_warmup" in t and "cancel-in-progress: false" in t
