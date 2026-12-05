"""PR #45: the recovery tick lease replaces the session advisory lock that broke on the Neon pooler."""
import pathlib
import re
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from ops import recovery_warmup, tick_lease

ROOT = pathlib.Path(__file__).resolve().parent.parent
T0 = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
SESSION_LOCK = re.compile(r"pg_(try_)?advisory_lock\(|pg_advisory_unlock\(")


@contextmanager
def _same(conn):
    yield conn


def _factory(pg):
    return lambda: _same(pg)


def test_second_tick_is_refused_while_the_lease_is_held(pg):
    f = _factory(pg)
    assert tick_lease.take(f, "T", T0) is True
    assert tick_lease.take(f, "T", T0 + timedelta(minutes=5)) is False


def test_release_lets_the_next_tick_in(pg):
    f = _factory(pg)
    tick_lease.take(f, "T", T0)
    tick_lease.release(f, "T", T0 + timedelta(minutes=1))
    assert tick_lease.take(f, "T", T0 + timedelta(minutes=2)) is True


def test_a_crashed_tick_frees_itself_after_the_lease_expires(pg):
    f = _factory(pg)
    tick_lease.take(f, "T", T0)
    assert tick_lease.take(f, "T", T0 + timedelta(minutes=tick_lease.LEASE_MINUTES + 1)) is True


def test_release_failure_never_fails_a_finished_tick():
    def boom():
        raise RuntimeError("down")
    tick_lease.release(boom, "T")


def test_main_skips_without_running_when_the_lease_is_taken(monkeypatch):
    monkeypatch.setattr(tick_lease, "take", lambda *a, **k: False)
    monkeypatch.setattr(recovery_warmup, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ran")))
    assert recovery_warmup.main({}, connect_fn=lambda: None) == 0


def test_main_releases_the_lease_even_when_the_run_crashes(monkeypatch):
    seen = []
    monkeypatch.setattr(tick_lease, "take", lambda *a, **k: True)
    monkeypatch.setattr(tick_lease, "release", lambda *a, **k: seen.append("released"))
    monkeypatch.setattr(recovery_warmup, "run", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    assert recovery_warmup.main({}, connect_fn=lambda: None) == 1 and seen == ["released"]


def test_no_session_level_advisory_lock_anywhere_in_python_code():
    """Neon pooler = PgBouncer transaction mode: session locks and long-held connections break (S6). Use xact locks or a lease."""
    bad = []
    for path in ROOT.rglob("*.py"):
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith(("tests/", "apps/", ".git/")) or "node_modules" in rel:
            continue
        for n, line in enumerate(path.read_text().splitlines(), 1):
            if SESSION_LOCK.search(line) and "pooler-ok" not in line:
                bad.append(f"{rel}:{n}")
    assert not bad, f"session advisory lock found (use pg_try_advisory_xact_lock or ops/tick_lease): {bad}"
