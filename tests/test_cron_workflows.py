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


def test_sender_leaves_after_25_minutes_and_runs_every_30():
    t = text("sender")
    assert 'cron: "*/30 * * * *"' in t and "timeout-minutes: 29" in t


def test_backup_runs_before_the_restore_test():
    t = text("backup")
    assert "needs: backup" in t
    assert "github.event.schedule != '30 3 1 * *'" not in t
