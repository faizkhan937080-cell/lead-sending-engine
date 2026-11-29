"""check_pr_rules secret scan. Fake secrets are assembled at runtime so this file stays clean."""
import pytest

from tools.check_pr_rules import forbidden_path, scan_text, scan_tracked

FAKES = {
    "aws-access-key": "AKIA" + "ABCDEFGHIJKLMNOP",
    "github-token": "ghp" + "_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8",
    "api-key": "sk" + "-" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6",
    "slack-token": "xoxb" + "-" + "1234567890-abcdefghij",
    "private-key": "-----BEGIN " + "RSA PRIVATE KEY-----",
    "fernet-master-key": "FERNET_MASTER_KEY" + "=" + "A" * 43 + "=",
    "database-url-with-password": "postgresql://" + "admin:" + "s3cretPW" + "@host-pooler.neon.tech/db",
}


@pytest.mark.parametrize("label", sorted(FAKES))
def test_secret_patterns_detected_without_echoing_secret(label):
    hits = scan_text("x.py", f"value = '{FAKES[label]}'")
    assert hits == [f"x.py: possible {label}"]
    assert FAKES[label] not in hits[0]


def test_placeholders_and_normal_text_are_clean():
    clean = ("DATABASE_URL=postgresql://USER:" + "PASSWORD@HOST-pooler.REGION.aws.neon.tech/DB\n"
             "FERNET_MASTER_KEY=\npostgresql://postgres@localhost:5432/postgres\nhello world\n")
    assert scan_text("a.md", clean) == []


@pytest.mark.parametrize("path", [".env", "config/.env", ".env.local", ".env.production", "k.pem",
                                  "id.key", "leads.csv", "data/x.txt", "creds.json", "a/b/export.csv"])
def test_forbidden_paths_rejected(path):
    assert forbidden_path(path)


@pytest.mark.parametrize("path", [".env.example", ".claude/settings.json", "db/vault.py", "README.md"])
def test_allowed_paths_pass(path):
    assert forbidden_path(path) is None


def test_scan_tracked_reads_files_and_flags_leaks(tmp_path):
    (tmp_path / "ok.py").write_text("print('hi')\n")
    (tmp_path / "leak.py").write_text(f"KEY = '{FAKES['aws-access-key']}'\n")
    (tmp_path / ".env").write_text("A=1\n")
    (tmp_path / "bin.dat").write_bytes(b"\xff\xfe\x00\x01")
    errs = scan_tracked(tmp_path, ["ok.py", "leak.py", ".env", "bin.dat", "missing.py"])
    assert errs == ["leak.py: possible aws-access-key", ".env: env file is tracked"]
