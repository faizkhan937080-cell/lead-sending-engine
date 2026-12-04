"""Bug-Risk & Regression Shield (PR #42). Stdlib only. Runs in CI on every PR and inside check_pr_rules.

Scans the PR diff (merge-base with BASE_REF .. HEAD) plus whole-repo invariants with 12 checks:
 1 SOFT_DELETE  2 SAFETY_TAMPER  3 CHEAP_AI  4 BOT_SPEED  5 RB1_TOGGLE  6 MIGRATION  7 WORKFLOW  8 TELEMETRY
 9 SECRET_PII  10 FILE_SIZE  11 risk score (0-100, LOW/MEDIUM/HIGH)  12 FRONTEND_BUILD
Any CRITICAL finding blocks the merge (exit 1). Output names files, lines and rule codes only, never a secret.
Usage: python -m tools.bug_risk_guard [BASE_REF] [--json FILE] [--md FILE]
"""
import json
import re
import subprocess
import sys
from pathlib import Path

from tools import bug_risk_checks as C
from tools import bug_risk_invariants as I

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ("SOFT_DELETE", "SAFETY_TAMPER", "CHEAP_AI", "BOT_SPEED", "RB1_TOGGLE", "MIGRATION", "WORKFLOW", "TELEMETRY",
          "SECRET_PII", "FILE_SIZE", "RISK_SCORE", "FRONTEND_BUILD")
WEIGHTS = (("safety/", 40, "safety guard hash + double_lock tests"), ("db/migrations/", 25, "migrate twice on a copy (test_migrate_live)"),
           (".github/workflows/", 20, "dispatch the changed workflow once"), ("engine/", 15, "pytest engine + one warm-up tick"),
           ("reply-brain", 15, "reply brain Claude-only + 3-level toggle tests"), ("warmup", 10, "warm-up ramp + spam rule tests"),
           ("tools/", 10, "run tools/check_pr_rules.py"), ("ops/", 5, "run the changed ops module once"), ("apps/dashboard/", 5, "tsc + vitest + next build"))


def _git(*args):
    done = subprocess.run(["git", *args], capture_output=True, encoding="utf-8", cwd=ROOT)
    return done.stdout if done.returncode == 0 else None


def diff(base):
    """(changed files, {file: [(line, text)] added}). Empty when the base cannot be resolved."""
    mb = (_git("merge-base", base, "HEAD") or "").strip()
    if not mb:
        return [], {}
    changed = [f for f in (_git("diff", "--name-only", "--no-renames", "--diff-filter=AM", mb, "HEAD") or "").split("\n") if f]
    added, cur, n = {}, None, 0
    for line in (_git("diff", "-U0", "--no-renames", mb, "HEAD") or "").split("\n"):
        if line.startswith("+++ "):
            cur = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@"):
            n = int(re.search(r"\+(\d+)", line).group(1))
        elif cur and line.startswith("+"):
            added.setdefault(cur, []).append((n, line[1:]))
            n += 1
    return changed, added


def score(changed):
    """Deterministic 0-100 risk score from the sensitive areas a PR touches, plus the smoke tests they need."""
    total, smoke = 0, []
    for key, weight, test in WEIGHTS:
        if any(key in f for f in changed):
            total, smoke = total + weight, smoke + [test]
    total += 15 if len(changed) > 8 else 0
    total = min(total, 100)
    return total, ("LOW" if total <= 30 else "MEDIUM" if total <= 65 else "HIGH"), smoke


def run(base="origin/main", root=ROOT):
    changed, added = diff(base)
    lines_of = lambda rel: (root / rel).read_text().splitlines() if (root / rel).is_file() else []
    migr = [f for f in changed if f.startswith("db/migrations/") and f.endswith(".sql")]
    findings = (C.soft_delete(added, lines_of) + I.tamper(root) + I.cheap_ai(root) + I.bot_speed(root)
                + I.migrations(root, migr) + C.workflows(root) + C.telemetry(added) + C.secrets_pii(added)
                + C.sizes(root, changed) + C.frontend_gate(root))
    risk, level, smoke = score(changed)
    status = {c: ("FAIL" if any(f["check"] == c and f["severity"] == "CRITICAL" for f in findings) else "PASS") for c in CHECKS}
    status["RISK_SCORE"] = level
    return {"risk_score": risk, "level": level, "files_changed": len(changed), "checks": status,
            "critical": sum(f["severity"] == "CRITICAL" for f in findings), "findings": findings, "smoke_tests": smoke}


def markdown(r):
    rows = [f"## Bug-Risk Audit Report: {r['level']} ({r['risk_score']}/100)", "",
            f"Files changed: {r['files_changed']} | Critical findings: {r['critical']}", "", "| Check | Result |", "|---|---|"]
    rows += [f"| {c} | {s} |" for c, s in r["checks"].items()]
    if r["findings"]:
        rows += ["", "| Severity | Check | File:line | Probable bug | Required smoke test |", "|---|---|---|---|---|"]
        rows += [f"| {f['severity']} | {f['check']} | `{f['file']}:{f['line']}` | {f['bug_class']} | {f['smoke_test']} |" for f in r["findings"]]
    rows += ["", "Required smoke tests: " + ("; ".join(r["smoke_tests"]) or "none")]
    return "\n".join(rows) + "\n"


def critical_errors(base):
    """For check_pr_rules: one line per CRITICAL finding."""
    return [f"[RISK-CRITICAL] {f['check']} {f['file']}:{f['line']} {f['bug_class']}" for f in run(base)["findings"]
            if f["severity"] == "CRITICAL"]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    opts = {a: argv[i + 1] for i, a in enumerate(argv[:-1]) if a in ("--json", "--md")}
    base = next((a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or argv[i - 1] not in opts)), "origin/main")
    r = run(base)
    if "--json" in opts:
        Path(opts["--json"]).write_text(json.dumps(r, indent=2))
    if "--md" in opts:
        Path(opts["--md"]).write_text(markdown(r))
    print(markdown(r))
    return 1 if r["critical"] else 0


if __name__ == "__main__":
    sys.exit(main())
