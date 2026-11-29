import pytest

from safety import kill_switch as ks
from tests.helpers import add_sender


@pytest.mark.parametrize("paused,total,halt", [
    (0, 0, False), (0, 20, False), (1, 1, True), (1, 2, True), (1, 3, False), (2, 4, True),
    (1, 9, False), (4, 9, True), (5, 9, True),                 # small fleet: >= 50%
    (3, 10, True), (3, 15, False), (3, 14, True), (4, 20, False), (5, 20, True),
    (3, 100, False), (21, 100, True), (20, 100, False), (2, 5, False), (3, 5, True)])
def test_should_halt_thresholds(paused, total, halt):
    assert ks.should_halt(paused, total) is halt


def test_small_fleet_rule_catches_what_big_rule_misses():
    assert ks.should_halt(1, 2) and ks.should_halt(2, 4)      # < 3 paused, but >= 50% of a tiny fleet
    assert not ks.should_halt(2, 11)                           # 18%, and fewer than 3


def test_default_is_off_and_missing_row_fails_closed(pg):
    assert ks.is_global_send_enabled(pg) is False
    pg.execute("DELETE FROM system_config WHERE key = 'GLOBAL_SEND_ENABLED'")
    assert ks.is_global_send_enabled(pg) is False


@pytest.mark.parametrize("value,expected", [("true", True), ("TRUE", True), (" true ", True),
                                            ("false", False), ("yes", False), ("1", False)])
def test_flag_parsing(pg, value, expected):
    pg.execute("UPDATE system_config SET value = %s WHERE key = 'GLOBAL_SEND_ENABLED'", (value,))
    assert ks.is_global_send_enabled(pg) is expected


def _fleet(pg, active, paused):
    for i in range(active):
        add_sender(pg, f"ok{i}@x.example")
    for i in range(paused):
        add_sender(pg, f"p{i}@x.example", status="AUTH_PAUSED")


def test_auto_halt_turns_switch_off_and_audits(pg):
    pg.execute("UPDATE system_config SET value = 'true' WHERE key = 'GLOBAL_SEND_ENABLED'")
    _fleet(pg, active=2, paused=2)
    out = ks.auto_global_halt(pg)
    assert out == {"halted": True, "paused": 2, "total": 4}
    assert ks.is_global_send_enabled(pg) is False
    row = pg.execute("SELECT action, actor_email FROM admin_audit_log").fetchone()
    assert row == ("AUTO_GLOBAL_HALT", "system")


def test_healthy_fleet_is_left_alone(pg):
    pg.execute("UPDATE system_config SET value = 'true' WHERE key = 'GLOBAL_SEND_ENABLED'")
    _fleet(pg, active=9, paused=1)
    assert ks.auto_global_halt(pg)["halted"] is False
    assert ks.is_global_send_enabled(pg) is True
    assert pg.execute("SELECT count(*) FROM admin_audit_log").fetchone()[0] == 0


def test_code_never_turns_the_switch_on(pg):
    _fleet(pg, active=10, paused=0)
    ks.auto_global_halt(pg)
    assert ks.is_global_send_enabled(pg) is False


def test_halt_is_idempotent_and_audits_once(pg):
    _fleet(pg, active=1, paused=1)
    assert ks.auto_global_halt(pg)["halted"] is False      # already off: nothing to do
    pg.execute("UPDATE system_config SET value = 'true' WHERE key = 'GLOBAL_SEND_ENABLED'")
    assert ks.auto_global_halt(pg)["halted"] is True
    assert ks.auto_global_halt(pg)["halted"] is False
    assert pg.execute("SELECT count(*) FROM admin_audit_log").fetchone()[0] == 1


def test_disabled_senders_do_not_count_in_fleet(pg):
    _fleet(pg, active=3, paused=0)
    add_sender(pg, "idle1@x.example", status="STANDBY")
    add_sender(pg, "idle2@x.example", status="STANDBY")
    assert ks.fleet_counts(pg) == (0, 3)
