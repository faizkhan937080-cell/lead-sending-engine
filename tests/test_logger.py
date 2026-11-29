import io
import json

from core.logger import fail, get_logger, mask
from db import vault


def test_email_is_masked():
    out = mask("sent to jane.doe+tag@example.co.uk today")
    assert "jane" not in out and "example.co.uk" not in out
    assert "[email]" in out


def test_url_credentials_masked():
    out = mask("connecting postgresql://" + "appuser:" + "Sup3rPass" + "@db-pooler.example.com/x")
    assert "Sup3rPass" not in out and "appuser" not in out


def test_bearer_and_key_value_secrets_masked():
    assert "abcdef123456" not in mask("Authorization: Bearer abcdef123456")
    assert "hunter2xyz" not in mask("password=hunter2xyz")
    assert "tok123456" not in mask("api_key: tok123456")


def test_fernet_token_and_key_masked():
    key = vault.generate_key()
    token = vault.encrypt("secret-value", key=key)
    out = mask(f"key={key} token {token}")
    assert key not in out and token not in out


def test_long_hex_hash_masked():
    digest = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
    assert digest not in mask(f"sha {digest}")


def test_plain_text_and_identifiers_survive():
    text = "migration applied file=001_init_schema.sql count=1 db.connection_retry_helper_function"
    assert mask(text) == text


def test_structured_record_is_masked_json():
    buf = io.StringIO()
    get_logger("tests.mod", stream=buf).info(
        "lead jane@example.com saved", count=3, note="ping bob@corp.io", password="abc")
    rec = json.loads(buf.getvalue())
    assert rec["level"] == "INFO" and rec["module"] == "tests.mod" and rec["count"] == 3
    assert "jane" not in rec["msg"] and "bob" not in rec["note"]
    assert rec["password"] == "***"
    assert "example.com" not in buf.getvalue() and "corp.io" not in buf.getvalue()


def test_fail_prints_one_three_field_line_with_exception_line():
    buf = io.StringIO()
    try:
        raise ValueError("bad row for jane@example.com")
    except ValueError as exc:
        fail("db.sync", exc, stream=buf)
    out = buf.getvalue().strip()
    module, error, line = [p.strip() for p in out.removeprefix("[FAIL] ").split("|")]
    assert out.startswith("[FAIL] db.sync | ValueError:") and "\n" not in out
    assert module == "db.sync" and line.isdigit()
    assert "jane" not in error and "example.com" not in error


def test_fail_accepts_plain_message_and_line():
    buf = io.StringIO()
    fail("core.x", "token=abc12345secret", line=42, stream=buf)
    assert buf.getvalue().strip() == "[FAIL] core.x | token=*** | 42"


def test_fail_defaults_to_stderr(capsys):
    fail("core.x", "boom")
    assert capsys.readouterr().err.strip() == "[FAIL] core.x | boom | ?"
