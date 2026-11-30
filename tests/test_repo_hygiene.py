"""Repo-wide rules from CLAUDE.md, enforced as tests."""
import re
import subprocess
from pathlib import Path

from tools.check_pr_rules import APPROVAL_RE, scan_tracked

ROOT = Path(__file__).parent.parent
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache"}


def py_files():
    return [p for p in ROOT.rglob("*.py") if not SKIP_DIRS & set(p.relative_to(ROOT).parts)]


def test_every_python_file_is_under_150_lines():
    too_long = {str(p.relative_to(ROOT)): len(p.read_text().splitlines())
                for p in py_files() if len(p.read_text().splitlines()) >= 150}
    assert too_long == {}


def test_memory_files_respect_line_limits():
    assert len((ROOT / "CLAUDE.md").read_text().splitlines()) < 60
    assert len((ROOT / "STATE.md").read_text().splitlines()) < 80


def test_all_memory_and_gate_files_exist():
    for name in ("CLAUDE.md", "STATE.md", "ARCHITECTURE.md", "CHANGELOG.md", "SPEC_CHECKLIST.md",
                 ".claude/settings.json", "tools/check_pr_rules.py", ".github/workflows/ci_gate.yml",
                 "db/migrations/001_init_schema.sql"):
        assert (ROOT / name).is_file(), name


def test_requirements_are_exactly_pinned():
    lines = [ln for ln in (ROOT / "requirements.txt").read_text().splitlines() if ln.strip()]
    assert lines and all(re.fullmatch(r"[A-Za-z0-9_.\-]+(\[[a-z,]+\])?==\d+(\.\d+)*", ln) for ln in lines)


def test_gitignore_blocks_required_patterns():
    rules = (ROOT / ".gitignore").read_text().splitlines()
    for pattern in (".env", "*.json", "*.csv", "data/", "*.key", "*.pem", "__pycache__/", ".venv/"):
        assert pattern in rules, pattern


def test_session_hook_shows_state_md():
    import json
    hooks = json.loads((ROOT / ".claude/settings.json").read_text())["hooks"]["SessionStart"]
    commands = [h["command"] for entry in hooks for h in entry["hooks"]]
    assert any("STATE.md" in c for c in commands)


def test_workflow_defines_job_named_gate_running_rules_and_pytest():
    text = (ROOT / ".github/workflows/ci_gate.yml").read_text()
    assert re.search(r"^  gate:\s*$", text, re.M)
    assert "tools/check_pr_rules.py" in text and "pytest" in text and "fetch-depth: 0" in text


def test_owner_approval_lines_in_changelog_are_well_formed():
    """A standalone owner line `APPROVED-BY-FAIZ: YYYY-MM-DD <reason>` is allowed (check_pr_rules.py
    decides whether a PR needs one). A line that starts with the marker but is malformed, or one
    wrapped in other text, fails: it would not count as approval and must not look like one."""
    text = (ROOT / "CHANGELOG.md").read_text()
    for ln in text.splitlines():
        if "APPROVED-BY-FAIZ" in ln:
            assert APPROVAL_RE.match(ln), f"malformed approval line: {ln!r}"
    assert text.endswith("\n")


def test_tracked_files_have_no_secrets_or_forbidden_files():
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                         cwd=ROOT, capture_output=True, text=True)
    files = [f for f in out.stdout.splitlines() if f] if out.returncode == 0 else []
    assert files, "needs a git checkout"
    assert scan_tracked(ROOT, files) == []
