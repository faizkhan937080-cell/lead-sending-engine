"""Post-deploy verdict (PR #42). One job: turn the /api/health/env JSON into "OK" or the first failing check code.

Stdlib only. Prints one short code (no values from the response). Usage: python -m tools.health_verdict FILE HTTP_CODE
"""
import json
import sys
from pathlib import Path

MIGRATIONS = Path(__file__).resolve().parent.parent / "db" / "migrations"


def newest_migration():
    names = sorted(p.name for p in MIGRATIONS.glob("*.sql"))
    return names[-1] if names else ""


def verdict(body, http_code, newest=None):
    if str(http_code) != "200":
        return f"http_{str(http_code)[:3]}"
    if not isinstance(body, dict):
        return "bad_json"
    checks = (("db_ok", "db"), ("safety_guard_ok", "safety_guard"), ("v_live_senders_clean", "v_live_senders"))
    for field, code in checks:
        if body.get(field) is not True:
            return code
    if body.get("gemini_configured") and body.get("gemini_model_live_ok") is not True:
        return "gemini_model_404"
    if body.get("approved_leads_count") not in (0, None):
        return "approved_leads_nonzero"
    want = newest if newest is not None else newest_migration()
    if want and body.get("latest_migration") != want:
        return "migration_pending"
    return "OK"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        body = json.loads(Path(argv[0]).read_text())
    except (OSError, ValueError, IndexError):
        body = None
    print(verdict(body, argv[1] if len(argv) > 1 else "000"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
