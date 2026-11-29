from ops import event_bus
from tests.imap_fake import FakeImap
from tests.inbox_kit import NOW, one
from tests.test_watcher import reply, setup, watch


def test_os4_event_bus_refreshes_the_rollup_after_a_batch(pg, pg_factory):
    from ops import rollup_and_mirror
    sid = setup(pg)
    handler = rollup_and_mirror.attach(pg_factory, now_fn=lambda: NOW)
    try:
        watch(pg, sid, FakeImap({"INBOX": [(1, reply(), ())], "[Gmail]/Drafts": []}))
    finally:
        event_bus.unsubscribe(rollup_and_mirror.EVENT, handler)
    assert one(pg, "SELECT count(*) FROM dashboard_daily_rollups") == 1


def test_auth_paused_sender_is_skipped(pg):
    sid = setup(pg)
    pg.execute("UPDATE sender_accounts SET status = 'AUTH_PAUSED'")
    assert watch(pg, sid, FakeImap({"INBOX": []}))[0] == {"stopped": "sender_unavailable"}
