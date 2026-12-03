from ops import health_probes
from safety.safety_guard import compute_guard_sha256


class Drive:
    def __init__(self, ok=True):
        self.ok = ok

    def can_edit(self, rid):
        return self.ok


ENV = {"BUSINESS_ADDRESS": "1 Main Rd", "LEAD_SHEET_ID": "a", "SCREENSHOTS_FOLDER_ID": "b", "BACKUPS_FOLDER_ID": "c"}


def test_all_three_probes_green():
    env = {**ENV, "EXPECTED_SAFETY_GUARD_SHA256": compute_guard_sha256()}
    assert health_probes.probe(env, Drive()) == {"guard_ok": True, "compliance_ok": True, "drive_ok": True, "ntfy_ok": False}


def test_wrong_hash_missing_address_and_no_drive_access_are_red_or_unknown():
    out = health_probes.probe({**ENV, "BUSINESS_ADDRESS": " ", "EXPECTED_SAFETY_GUARD_SHA256": "0" * 64}, Drive(False))
    assert out == {"guard_ok": False, "compliance_ok": False, "drive_ok": False, "ntfy_ok": False}


def test_missing_expected_hash_fails_closed_and_unreachable_drive_is_unknown():
    out = health_probes.probe({"GOOGLE_SERVICE_ACCOUNT_JSON": ""})
    assert out["guard_ok"] is False and out["drive_ok"] is None
