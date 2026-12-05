"""PR #48: an empty sync is still a fresh sync, and an unrunnable Drive probe says why."""
from contextlib import contextmanager

from ops import health_probes
from sync import checkpoint
from sync.sync_bridge import run_sync


@contextmanager
def _same(conn):
    yield conn


class EmptySheet:
    def read_rows(self, tab, start, count):
        return ["a"], []


def test_touch_refreshes_time_but_keeps_row_and_hash(pg):
    checkpoint.write_checkpoint(pg, "S", "Leads", 7, "h")
    pg.execute("UPDATE sync_checkpoints SET last_synced_at = now() - interval '50 hours'")
    checkpoint.touch_checkpoint(pg, "S", "Leads")
    row = pg.execute("SELECT last_synced_row, last_row_hash, now() - last_synced_at < interval '1 minute' "
                     "FROM sync_checkpoints").fetchone()
    assert row == (7, "h", True)


def test_sync_with_no_new_rows_refreshes_the_checkpoint_time(pg):
    checkpoint.write_checkpoint(pg, "S", "Leads", 1, None)
    pg.execute("UPDATE sync_checkpoints SET last_synced_at = now() - interval '50 hours'")
    run_sync(lambda: _same(pg), EmptySheet(), "S", "Leads")
    assert pg.execute("SELECT now() - last_synced_at < interval '1 minute' FROM sync_checkpoints").fetchone()[0]


def test_drive_probe_logs_the_error_type_when_it_cannot_run(monkeypatch):
    seen = []
    monkeypatch.setattr(health_probes.log, "warning", lambda msg, **kw: seen.append(kw))

    class Boom:
        @classmethod
        def from_env(cls, env=None):
            raise ValueError("secret-looking text must not be logged")
    import adapters.google_drive as gd
    monkeypatch.setattr(gd, "DriveAdapter", Boom)
    out = health_probes.probe({"EXPECTED_SAFETY_GUARD_SHA256": ""})
    assert out["drive_ok"] is None and seen == [{"error": "ValueError"}]
