"""Health probes (MA8, M1, X6). One job: three yes/no facts for the dashboard diagnostics bar.

guard_ok       safety_guard.py hash equals the approved EXPECTED_SAFETY_GUARD_SHA256 (MA8)
compliance_ok  a business address is configured for the email footer (M1, M4, B1)
ntfy_ok        a phone-alert target is set for the workers (PR #32);
drive_ok       the service account may edit the Extraction Sheet, Screenshots/ and Backups/ (X6);
               None = could not be checked. Runs outside any DB session (it makes HTTP calls).
"""
import os

from core.logger import get_logger
from ops.ntfy_notifier import resolve_url
from safety.preflight import OK, check_drive
from safety.safety_guard import verify_guard_integrity

log = get_logger("ops.health_probes")


def probe(env=None, drive=None):
    env = os.environ if env is None else env
    out = {"guard_ok": bool(verify_guard_integrity(env.get("EXPECTED_SAFETY_GUARD_SHA256", ""))),
           "compliance_ok": bool((env.get("BUSINESS_ADDRESS") or "").strip()), "drive_ok": None,
           "ntfy_ok": resolve_url(env) is not None}     # PR #32: the worker side of phone alerts (NTFY_TOPIC_URL or NTFY_TOPIC)
    try:
        from adapters.google_drive import DriveAdapter, resource_ids
        checks = check_drive(drive or DriveAdapter.from_env(env), resource_ids(env))
        out["drive_ok"] = all(c.status == OK for c in checks)
    except Exception as exc:                            # PR #48: "could not be checked" must say why (type only, no secrets)
        log.warning("drive probe could not run", error=type(exc).__name__)
        out["drive_ok"] = None
    return out
