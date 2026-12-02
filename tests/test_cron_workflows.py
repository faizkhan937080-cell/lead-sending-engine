"""PR #16: the scheduled workflows exist, are gated by their ENABLE_* variable and never overlap."""
from pathlib import Path

W = Path(__file__).resolve().parent.parent / ".github" / "workflows"
GATES = {"sync": ("ENABLE_SYNC", "sync.sync_bridge"), "sender": ("ENABLE_SENDER", "ops.sender_run"),
         "sticky_hold": ("ENABLE_STICKY_HOLD", "ops.daily_maintenance")}


def text(name):
    return (W / f"{name}.yml").read_text()


def test_each_new_workflow_is_gated_manual_runnable_and_single_flight():
    for name, (flag, module) in GATES.items():
        t = text(name)
        assert f"vars.{flag} == 'true'" in t and "workflow_dispatch:" in t and "schedule:" in t
        assert f"group: {name}" in t and "cancel-in-progress: false" in t
        assert f"python -m {module}" in t


def test_no_workflow_sets_the_send_switches():
    for name in GATES:
        t = text(name)
        assert "GLOBAL_SEND_ENABLED:" not in t and "DRY_RUN:" not in t


def test_schedules_are_off_peak_and_region_aware():
    assert 'cron: "17 13,14,15 * * *"' in text("sender") and 'cron: "43 4,5,6 * * *"' in text("sender")
    assert 'cron: "0 0 * * *"' in text("sync") and 'cron: "37 */6 * * *"' in text("sticky_hold")


def test_sender_leaves_after_25_minutes():
    assert "timeout-minutes: 29" in text("sender") and "MAX_RUN_SECONDS=1500" in text("sender")
    assert "MAX_RUN_SECONDS = 1500" in (W.parent.parent / "engine" / "sender.py").read_text()


def test_sync_workflow_also_flushes_the_dnc_tab_after_the_sync():
    t = text("sync")
    assert t.index("sync.sync_bridge") < t.index("sync.reverse_dnc")


def test_backup_step_runs_before_the_restore_test_in_the_same_job():
    t = text("backup")
    assert t.count("\n  restore_test:") == 0 and "if: ${{ vars.ENABLE_BACKUP == 'true' }}" in t
    assert t.index("python -m db.backup") < t.index("python -m db.restore_test")
    assert "github.event.schedule == '30 3 1 * *'" in t
