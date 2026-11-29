import pytest

from smoke_test import run_smoke
from tests.conftest import URL


@pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
def test_smoke_end_to_end_passes(capsys):
    assert run_smoke.main(URL) == 0
    out = capsys.readouterr().out
    assert out.count("[SMOKE] PASS") == 5 and "FAIL" not in out


def test_smoke_skips_cleanly_without_a_database(monkeypatch, capsys):
    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
    assert run_smoke.main(None) == 2 and "SKIPPED" in capsys.readouterr().out
