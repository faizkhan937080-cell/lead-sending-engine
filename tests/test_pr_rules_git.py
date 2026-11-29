"""End-to-end gate runs against throwaway git repos (real merge-base and diff)."""
import subprocess

import pytest

from tools.check_pr_rules import main

CL = "# CHANGELOG\n\n## PR #1\n- first\n"
OK_LINE = "APPROVED-BY-FAIZ: 2026-12-01 owner approved this change"


class Repo:
    def __init__(self, path):
        self.path = path
        self.git("init", "-q", "-b", "main")

    def git(self, *args):
        cmd = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args]
        return subprocess.run(cmd, cwd=self.path, check=True, capture_output=True, text=True)

    def commit(self, files, msg="c"):
        for name, text in files.items():
            target = self.path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    r = Repo(tmp_path)
    r.commit({"CHANGELOG.md": CL, "STATE.md": "state v1\n", "a.py": "x = 1\n"}, "base")
    r.git("checkout", "-q", "-b", "feature")
    monkeypatch.chdir(tmp_path)
    return r


def test_valid_code_pr_passes(repo, capsys):
    repo.commit({"a.py": "x = 2\n", "STATE.md": "state v2\n", "CHANGELOG.md": CL + "- second\n"})
    assert main(["main"]) == 0 and "[GATE] OK" in capsys.readouterr().out


def test_code_pr_without_state_fails(repo, capsys):
    repo.commit({"a.py": "x = 2\n", "CHANGELOG.md": CL + "- second\n"})
    assert main(["main"]) == 1 and "STATE.md was not updated" in capsys.readouterr().out


def test_code_pr_without_changelog_fails(repo, capsys):
    repo.commit({"a.py": "x = 2\n", "STATE.md": "state v2\n"})
    assert main(["main"]) == 1 and "no new entry" in capsys.readouterr().out


def test_tampered_changelog_history_fails(repo, capsys):
    repo.commit({"CHANGELOG.md": CL.replace("first", "rewritten") + "- second\n"})
    assert main(["main"]) == 1 and "append-only" in capsys.readouterr().out


def test_protected_change_needs_standalone_approval(repo, capsys):
    files = {"tools/check_pr_rules.py": "# edited\n", "STATE.md": "state v2\n"}
    repo.commit({**files, "CHANGELOG.md": CL + "- touched gate\n"})
    assert main(["main"]) == 1 and "APPROVED-BY-FAIZ" in capsys.readouterr().out
    repo.commit({"CHANGELOG.md": CL + "- touched gate\n" + OK_LINE + "\n"})
    assert main(["main"]) == 0


def test_approval_inside_a_bullet_is_rejected(repo, capsys):
    repo.commit({"safety/g.py": "# g\n", "STATE.md": "s2\n",
                 "CHANGELOG.md": CL + "- " + OK_LINE + "\n"})
    assert main(["main"]) == 1 and "APPROVED-BY-FAIZ" in capsys.readouterr().out


def test_bootstrap_skips_diff_rules_but_still_scans(tmp_path, monkeypatch, capsys):
    r = Repo(tmp_path)
    r.commit({"README.md": "hello\n"}, "initial")
    r.git("checkout", "-q", "-b", "pr-1")
    r.commit({"CHANGELOG.md": CL, "tools/check_pr_rules.py": "# new\n"})
    monkeypatch.chdir(tmp_path)
    assert main(["main"]) == 0 and "bootstrap" in capsys.readouterr().out
    r.commit({".env": "A=1\n"})
    assert main(["main"]) == 1 and ".env: env file is tracked" in capsys.readouterr().out


def test_unresolvable_base_fails_closed(repo, capsys):
    assert main(["origin/nope"]) == 1 and "cannot resolve base ref" in capsys.readouterr().out


def test_leaked_secret_in_pr_fails(repo, capsys):
    leak = "AKIA" + "ABCDEFGHIJKLMNOP"
    repo.commit({"a.py": f"k = '{leak}'\n", "STATE.md": "s2\n", "CHANGELOG.md": CL + "- s\n"})
    assert main(["main"]) == 1
    out = capsys.readouterr().out
    assert "possible aws-access-key" in out and leak not in out
