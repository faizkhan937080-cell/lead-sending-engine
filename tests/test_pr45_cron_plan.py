"""PR #45: the Cloudflare cron plan must keep the dashboard heartbeat (R5, red after 45 min) green."""
import pathlib
import re

DIR = pathlib.Path(__file__).resolve().parent.parent / "apps" / "cron-dispatcher"
HEARTBEAT_LIMIT_MIN = 45


def _plan():
    src = (DIR / "worker.js").read_text()
    return {m.group(1): re.findall(r'"([\w]+\.yml)"', m.group(2))
            for m in re.finditer(r'"([^"]+)":\s*\[([^\]]*)\]', src.split("const PLAN")[1].split("};")[0])}


def _minutes(cron):
    m = re.match(r"\*/(\d+) \* \* \* \*$", cron)
    return int(m.group(1)) if m else None


def test_imap_watcher_runs_more_often_than_the_heartbeat_limit():
    every = [_minutes(c) for c, files in _plan().items() if "imap_watcher.yml" in files]
    assert every and min(e for e in every if e) <= 30 < HEARTBEAT_LIMIT_MIN


def test_every_planned_cron_is_declared_in_wrangler_and_back():
    toml = (DIR / "wrangler.toml").read_text()
    declared = set(re.findall(r'"([^"]+)"', toml.split("crons =")[1]))
    assert declared == set(_plan())
    assert len(declared) <= 5, "Cloudflare free plan allows 5 cron triggers"


def test_every_planned_workflow_file_exists():
    flows = pathlib.Path(__file__).resolve().parent.parent / ".github" / "workflows"
    for files in _plan().values():
        for f in files:
            assert (flows / f).exists(), f


def test_rollup_runs_inside_the_risk_sentinel_70_minute_window():
    """PR #51: a 2-hourly rollup made the sentinel raise CRITICAL 'Rollup runner has not run for over 70 minutes' every cycle."""
    every = [_minutes(c) for c, files in _plan().items() if "rollup_mirror.yml" in files]
    assert every and min(e for e in every if e) <= 30


def test_all_database_jobs_share_one_wake_so_neon_free_compute_can_sleep():
    """PR #53: Neon free = 100 CU-h/month; separate 15/30-min wakes kept the compute awake ~60% of the month."""
    plan = _plan()
    assert set(plan) <= {"*/30 * * * *", "30 15 * * *"}
    assert {"recovery_warmup.yml", "rollup_mirror.yml", "imap_watcher.yml"} <= set(plan["*/30 * * * *"])
