"""PR rule gate (AM1-AM4). PROTECTED. Stdlib only: runs before pip install. Exit 1 blocks. Rules: code/workflow/config PR
needs STATE.md + a new CHANGELOG.md entry; CHANGELOG.md is append-only; protected files need a standalone `APPROVED-BY-FAIZ:
YYYY-MM-DD <reason>` line; no tracked secrets; PR #42: no CRITICAL Bug-Risk Shield finding. Usage: [BASE_REF]"""
import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

PROTECTED_PREFIXES = ("safety/",)
PROTECTED_FILES = frozenset({"tools/check_pr_rules.py", ".github/workflows/ci_gate.yml"})
CODE_SUFFIXES = (".py", ".sql", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".txt", ".json",
                 ".gitignore", ".env.example")  # also matches the dotfiles of those names
CODE_PREFIXES = (".github/", ".claude/")
APPROVAL_RE = re.compile(r"^APPROVED-BY-FAIZ: (\d{4}-\d{2}-\d{2}) (\S.*)$")
MAX_SCAN_BYTES = 1_000_000
SECRET_PATTERNS = {
    "aws-access-key": r"AKIA[0-9A-Z]{16}",
    "github-token": r"gh[pousr]_[A-Za-z0-9]{36,}",
    "github-pat": r"github_pat_[A-Za-z0-9_]{50,}",
    "api-key": r"sk-[A-Za-z0-9_\-]{32,}",
    "slack-token": r"xox[abprs]-[A-Za-z0-9\-]{10,}",
    "private-key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "fernet-master-key": r"FERNET_MASTER_KEY\s*[=:]\s*['\"]?[A-Za-z0-9_\-]{43}=",
    "database-url-with-password":
        r"postgres(?:ql)?://[^:\s/@]+:(?!PASSWORD\b|\*|<|\$|\{)[^@\s]{4,}@[\w.\-]+",
}


def is_protected(path):
    return path in PROTECTED_FILES or path.startswith(PROTECTED_PREFIXES)


def is_code_change(path):
    return path.endswith(CODE_SUFFIXES) or path.startswith(CODE_PREFIXES)


def approval_lines(appended, base):
    """Valid standalone approval lines inside the newly appended CHANGELOG text."""
    lines = appended.split("\n")
    if base and not base.endswith("\n"):
        lines = lines[1:]  # first line is glued to old history: not standalone
    found = []
    for line in lines:
        match = APPROVAL_RE.match(line.rstrip("\r"))
        if match:
            try:
                dt.date.fromisoformat(match.group(1))
            except ValueError:
                continue
            found.append(line)
    return found


def evaluate(changed, base_cl, head_cl):
    """Diff rules. changed = set of paths; returns a list of violations."""
    if head_cl is None:
        return ["CHANGELOG.md is missing"]
    if not head_cl.startswith(base_cl):
        return ["CHANGELOG.md is append-only: existing history was modified"]
    appended = head_cl[len(base_cl):]
    errs = []
    if any(is_code_change(p) for p in changed):
        if "STATE.md" not in changed:
            errs.append("code/workflow/config changed but STATE.md was not updated")
        if not appended.strip():
            errs.append("code/workflow/config changed but CHANGELOG.md has no new entry")
    touched = sorted(p for p in changed if is_protected(p))
    if touched and not approval_lines(appended, base_cl):
        errs.append("protected files changed (" + ", ".join(touched) + ") without a standalone "
                    "'APPROVED-BY-FAIZ: YYYY-MM-DD <reason>' line added to CHANGELOG.md")
    return errs


def forbidden_path(path):
    name = path.rsplit("/", 1)[-1]
    if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
        return "env file is tracked"
    if name.endswith((".pem", ".key")):
        return "key file is tracked"
    if name.endswith(".csv") or path.startswith("data/"):
        return "data file is tracked"
    if name.endswith(".json") and path != ".claude/settings.json":
        return "json file is tracked"
    return None


def scan_text(path, text):
    """Names matched patterns only; never echoes the secret itself."""
    return [f"{path}: possible {label}" for label, rx in SECRET_PATTERNS.items()
            if re.search(rx, text)]


def scan_tracked(root, files):
    errs = []
    for rel in files:
        reason = forbidden_path(rel)
        if reason:
            errs.append(f"{rel}: {reason}")
            continue
        path = Path(root) / rel
        if not path.is_file() or path.stat().st_size > MAX_SCAN_BYTES:
            continue
        try:
            errs += scan_text(rel, path.read_text(encoding="utf-8"))
        except UnicodeDecodeError:
            continue
    return errs


def _git(*args, raw=False):
    """Run git; returns stdout, or None when git fails. raw keeps the trailing newline."""
    done = subprocess.run(["git", *args], capture_output=True, encoding="utf-8")
    if done.returncode != 0:
        return None
    return done.stdout if raw else done.stdout.rstrip("\n")


def diff_errors(base_ref):
    """Resolve the base, then apply the diff rules. Bootstrap = base has no CHANGELOG yet."""
    if _git("rev-parse", "--verify", f"{base_ref}^{{commit}}") is None:
        return [f"cannot resolve base ref '{base_ref}' (CI must fetch full history)"]
    merge_base = _git("merge-base", base_ref, "HEAD")
    if not merge_base:
        return ["no merge-base with the base ref"]
    base_cl = _git("show", f"{merge_base}:CHANGELOG.md", raw=True)
    if base_cl is None:
        print("[GATE] bootstrap: base has no CHANGELOG.md, diff rules skipped")
        return []
    changed = set(_git("diff", "--name-only", "--no-renames", merge_base, "HEAD").split("\n"))
    return evaluate(changed - {""}, base_cl, _git("show", "HEAD:CHANGELOG.md", raw=True))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    errs = diff_errors(argv[0] if argv else "origin/main")
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tools.bug_risk_guard import critical_errors      # PR #42: 12-check Bug-Risk Shield (stdlib only)
    errs += critical_errors(argv[0] if argv else "origin/main")
    tracked = [f for f in (_git("ls-files") or "").split("\n") if f]
    errs += scan_tracked(".", tracked)
    for err in errs:
        print(f"[FAIL] check_pr_rules | {err} | -")
    print("[GATE] FAILED" if errs else "[GATE] OK")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
