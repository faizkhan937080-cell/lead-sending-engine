"""Risk push (PR #42). One job: phone alert when a PR's Bug-Risk report is CRITICAL or HIGH. Codes and numbers only.

Usage: python -m tools.risk_push risk.json PR_NUMBER. Silent when ntfy is not configured or the report is clean.
"""
import json
import sys
from pathlib import Path


def message(report, pr):
    if not report or (report.get("critical", 0) == 0 and report.get("level") != "HIGH"):
        return None
    pr = "".join(ch for ch in str(pr) if ch.isalnum())[:10]
    return f"PR {pr}: risk {report.get('level')} ({report.get('risk_score')}/100), critical findings {report.get('critical', 0)}"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        report = json.loads(Path(argv[0]).read_text())
    except (OSError, ValueError, IndexError):
        return 0
    text = message(report, argv[1] if len(argv) > 1 else "")
    if text:
        from ops import ntfy_notifier
        ntfy_notifier.send("Risk Shield", text, ntfy_notifier.URGENT if report.get("critical") else ntfy_notifier.HIGH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
