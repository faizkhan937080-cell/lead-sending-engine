"""check_pr_rules.evaluate(): STATE/CHANGELOG rule, append-only history, approval line."""
from tools.check_pr_rules import approval_lines, evaluate, is_code_change, is_protected

BASE = "# CHANGELOG\n\n## PR #1\n- first entry\n"
GOOD_NEW = BASE + "\n## PR #2\n- second entry\n"
OK_LINE = "APPROVED-BY-FAIZ: 2026-12-01 touch safety guard for limits"


def test_clean_code_pr_passes():
    assert evaluate({"db/x.py", "STATE.md", "CHANGELOG.md"}, BASE, GOOD_NEW) == []


def test_code_without_state_md_fails():
    errs = evaluate({"db/x.py", "CHANGELOG.md"}, BASE, GOOD_NEW)
    assert any("STATE.md" in e for e in errs)


def test_code_without_changelog_entry_fails():
    errs = evaluate({"db/x.py", "STATE.md"}, BASE, BASE)
    assert any("CHANGELOG.md has no new entry" in e for e in errs)


def test_workflow_and_config_changes_count_as_code():
    for path in (".github/workflows/other.yml", "requirements.txt", "pytest.ini", ".gitignore",
                 "db/migrations/002_x.sql", ".claude/settings.json", "tests/test_x.py"):
        assert is_code_change(path), path
    for path in ("README.md", "ARCHITECTURE.md", "SPEC_CHECKLIST.md"):
        assert not is_code_change(path), path


def test_docs_only_pr_needs_no_state_or_changelog_entry():
    assert evaluate({"README.md"}, BASE, BASE) == []


def test_tampered_history_fails():
    edited = BASE.replace("first entry", "edited entry") + "- more\n"
    assert any("append-only" in e for e in evaluate({"CHANGELOG.md", "STATE.md", "a.py"}, BASE, edited))
    deleted_line = "# CHANGELOG\n\n## PR #1\n\n## PR #2\n- new\n"
    assert any("append-only" in e for e in evaluate({"CHANGELOG.md"}, BASE, deleted_line))
    assert any("append-only" in e for e in evaluate({"CHANGELOG.md"}, BASE, ""))


def test_deleted_changelog_fails():
    assert evaluate({"CHANGELOG.md"}, BASE, None) == ["CHANGELOG.md is missing"]


def test_protected_files_need_approval_line():
    changed = {"safety/safety_guard.py", "STATE.md", "CHANGELOG.md"}
    errs = evaluate(changed, BASE, GOOD_NEW)
    assert any("APPROVED-BY-FAIZ" in e and "safety/safety_guard.py" in e for e in errs)
    assert evaluate(changed, BASE, GOOD_NEW + OK_LINE + "\n") == []


def test_each_protected_path_is_detected():
    assert is_protected("safety/anything.py")
    assert is_protected("tools/check_pr_rules.py")
    assert is_protected(".github/workflows/ci_gate.yml")
    assert not is_protected("tools/other.py") and not is_protected("core/logger.py")


def test_approval_must_be_standalone_whole_line():
    changed = {"tools/check_pr_rules.py", "STATE.md", "CHANGELOG.md"}
    for bad in (
        "- note: APPROVED-BY-FAIZ: 2026-12-01 sneaky\n",          # inside prose/bullet
        "text APPROVED-BY-FAIZ: 2026-12-01 sneaky\n",              # prefix text
        "`APPROVED-BY-FAIZ: 2026-12-01 sneaky`\n",                 # in code ticks
        "APPROVED-BY-FAIZ 2026-12-01 no colon\n",                  # wrong shape
        "APPROVED-BY-FAIZ: 2026-12-01\n",                          # no reason
        "APPROVED-BY-FAIZ: 12/01/2026 wrong date format\n",
        "APPROVED-BY-FAIZ: 2026-13-45 impossible date\n",
        "approved-by-faiz: 2026-12-01 lowercase\n",
    ):
        errs = evaluate(changed, BASE, GOOD_NEW + bad)
        assert any("APPROVED-BY-FAIZ" in e for e in errs), bad


def test_approval_line_already_in_old_history_does_not_count():
    base = BASE + OK_LINE + "\n"
    errs = evaluate({"safety/x.py", "STATE.md", "CHANGELOG.md"}, base, base + "\n## PR #3\n- x\n")
    assert any("APPROVED-BY-FAIZ" in e for e in errs)


def test_approval_glued_to_previous_line_is_not_standalone():
    base = "# CHANGELOG\n- entry without newline"
    assert approval_lines(OK_LINE + "\n", base) == []
    assert approval_lines("\n" + OK_LINE + "\n", base) == [OK_LINE]


def test_crlf_line_endings_accepted():
    assert approval_lines("\n" + OK_LINE + "\r\n", BASE) == [OK_LINE + "\r"]
