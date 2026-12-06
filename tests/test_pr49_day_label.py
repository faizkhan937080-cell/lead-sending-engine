"""PR #49: the dashboard's warm-up day count must use the same number of days as the graduation rule."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_dashboard_gate_days_equal_the_engine_graduation_days():
    engine = int(re.search(r"MIN_WARMUP_DAY\s*=\s*[\d, ]*?(\d+)\s*$", (ROOT / "engine/graduation.py").read_text().split("MIN_CHECKS")[1].splitlines()[0]).group(1))
    gate = int(re.search(r"GATE = \{[^}]*days:\s*(\d+)", (ROOT / "apps/dashboard/src/lib/health.ts").read_text()).group(1))
    assert gate == engine == 14


def test_no_hardcoded_day_denominator_in_dashboard_labels():
    for rel in ("apps/dashboard/src/lib/health.ts", "apps/dashboard/src/lib/status.ts"):
        assert not re.search(r"Day \$\{[^}]+\}/\d+", (ROOT / rel).read_text()), rel
