"""PR #20: cloud bulk importer. Parsing, per-line isolation, WARMUP + clamp, encryption, audit without PII."""
from cryptography.fernet import Fernet

from db import vault
from ops import import_senders_cloud as imp

PW = "abcd efgh ijkl mnop"
KEY = Fernet.generate_key().decode()


def test_parse_defaults_and_errors():
    rows = imp.parse(f"A@Gmail.com | {PW} | Ann\nb@gmail.com | abcd efgh ijkl mno | B\nc@gmail.com | {PW} | C | EU\n"
                     f"d@gmail.com,{PW},D,IN,500\n\n")
    assert rows[0][1] == {"email": "a@gmail.com", "password": "abcdefghijklmnop", "name": "Ann", "pool": "US",
                          "provider": "gmail", "cap": 5}
    assert rows[1][2] == "BAD_PASSWORD_LENGTH_15" and rows[2][2] == "BAD_POOL"
    assert rows[3][1]["cap"] == 15 and rows[3][1]["pool"] == "IN"          # SD3 ceiling, never edited


def test_a_failed_login_only_fails_its_own_line(pg, monkeypatch):
    monkeypatch.setenv("FERNET_MASTER_KEY", KEY)
    pg.execute("INSERT INTO organizations (tenant_id, name) VALUES ('agency_self', 'A') ON CONFLICT DO NOTHING")
    text = f"good@gmail.com | {PW} | Good\nbad@gmail.com | {PW} | Bad\nshort@gmail.com | abc | S"
    check = lambda r: "SMTP_FAILED" if r["email"].startswith("bad") else None
    out = imp.run(text, connect_fn=lambda: _Same(pg), check=check)
    assert out == [(1, "ADDED"), (2, "SMTP_FAILED"), (3, "BAD_PASSWORD_LENGTH_3")]
    row = pg.execute("SELECT status, daily_limit, geo_pool, sender_credentials_enc FROM sender_accounts "
                     "WHERE email = 'good@gmail.com'").fetchone()
    assert row[:3] == ("WARMUP", 5, "US") and "abcdefgh" not in row[3] and row[3].startswith("gAAAAA")
    assert vault.decrypt(row[3]) == "abcdefghijklmnop"
    assert pg.execute("SELECT count(*) FROM sender_accounts WHERE email = 'bad@gmail.com'").fetchone()[0] == 0
    audit = pg.execute("SELECT target_id, metadata_json::text FROM admin_audit_log "
                       "WHERE action = 'BULK_IMPORT_SENDER'").fetchone()
    assert audit[0] is None and "gmail" not in audit[1] and "abcd" not in audit[1]
    again = imp.run(text.split("\n")[0], connect_fn=lambda: _Same(pg), check=lambda r: None)
    assert again == [(1, "UPSERTED")]


def test_main_prints_codes_only(pg, monkeypatch, capsys):
    monkeypatch.setenv("FERNET_MASTER_KEY", KEY)
    monkeypatch.setattr(imp, "live_check", lambda r: "IMAP_FAILED")
    assert imp.main({"BULK_SENDERS_CSV": f"x@gmail.com | {PW}"}, lambda: _Same(pg)) == 2
    printed = capsys.readouterr().out
    assert "line 1: IMAP_FAILED" in printed and "gmail" not in printed and "abcd" not in printed
    assert imp.main({"BULK_SENDERS_CSV": ""}, lambda: _Same(pg)) == 1


class _Same:
    """Lets run() use the test's own connection inside `with connect_fn() as conn, conn.transaction()`."""
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *a):
        return False
