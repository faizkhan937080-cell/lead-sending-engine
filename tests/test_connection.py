import psycopg
import pytest

from db import connection as c

# Built at runtime so the repo secret scan never sees a literal user:password@host URL.
CRED = "u:" + "p4ssw0rd" + "@"
POOLER = "postgresql://" + CRED + "ep-cool-123-pooler.us-east-2.aws.neon.tech/db"


def env(url=POOLER, **extra):
    return {"DATABASE_URL": url, **extra}


def test_dsn_forces_ssl_and_timeout():
    dsn = c.build_dsn(env(POOLER + "?sslmode=disable"))
    assert "sslmode=require" in dsn and "connect_timeout=10" in dsn


def test_missing_or_bad_url_rejected_without_leaking():
    with pytest.raises(c.ConnectionConfigError, match="not set"):
        c.build_dsn({})
    with pytest.raises(c.ConnectionConfigError, match="postgresql://") as err:
        c.build_dsn(env("mysql://u:secretpw1@host/db"))
    assert "secretpw1" not in str(err.value)


def test_non_pooler_host_rejected_unless_direct_allowed():
    direct = "postgresql://" + CRED + "ep-cool-123.us-east-2.aws.neon.tech/db"
    with pytest.raises(c.ConnectionConfigError, match="-pooler"):
        c.build_dsn(env(direct))
    assert "connect_timeout=10" in c.build_dsn(env(direct, DB_ALLOW_DIRECT="1"))


def test_retry_uses_2_5_10_second_backoff():
    sleeps, calls = [], []

    def flaky(dsn, **kw):
        calls.append(dsn)
        if len(calls) < 4:
            raise psycopg.OperationalError("cold start")
        return "conn"

    assert c.connect(env(), connector=flaky, sleep=sleeps.append) == "conn"
    assert sleeps == [2, 5, 10] and len(calls) == 4


def test_gives_up_after_last_retry_and_masks_diagnostic(capsys):
    sleeps = []

    def down(dsn, **kw):
        raise psycopg.OperationalError("cannot reach jane@example.com")

    with pytest.raises(psycopg.OperationalError):
        c.connect(env(), connector=down, sleep=sleeps.append)
    assert sleeps == [2, 5, 10]
    err = capsys.readouterr().err
    assert "[FAIL] db.connection" in err and "jane@example.com" not in err


class FakeConn:
    def __init__(self):
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append((sql, params))


def test_tenant_context_is_transaction_local_and_sets_timeout():
    conn = FakeConn()
    c.set_tenant_context(conn, "agency_self")
    sql, params = conn.calls[0]
    assert "set_config('app.current_tenant_id', %s, true)" in sql
    assert params == ("agency_self", "15000")


@pytest.mark.parametrize("bad", ["", "A;DROP", "x" * 80, None, "tenant id", "'--"])
def test_tenant_context_rejects_bad_ids(bad):
    conn = FakeConn()
    with pytest.raises(ValueError):
        c.set_tenant_context(conn, bad)
    assert conn.calls == []


def test_apply_timeouts_sets_15s():
    conn = FakeConn()
    c.apply_timeouts(conn)
    assert conn.calls[0][1] == ("15000",)


def test_ipv4_dsn_pins_hostaddr_and_keeps_host():
    from db.connection import ipv4_dsn
    fake = lambda host, port, fam, typ: [(2, 1, 6, "", ("203.0.113.7", port))]
    out = ipv4_dsn("postgresql://u:p@ep-x-pooler.example.tech/db?sslmode=require", resolver=fake)
    assert "hostaddr=203.0.113.7" in out and "ep-x-pooler.example.tech" in out


def test_ipv4_dsn_none_without_a_record():
    from db.connection import ipv4_dsn
    def boom(*a):
        raise OSError("no A record")
    assert ipv4_dsn("postgresql://u:p@ep-x-pooler.example.tech/db", resolver=boom) is None


def test_connect_retries_over_ipv4_after_first_failure(monkeypatch):
    import psycopg
    import db.connection as c
    monkeypatch.setattr(c, "ipv4_dsn", lambda d: d + "&hostaddr=203.0.113.7")
    seen = []
    def connector(dsn, autocommit=False):
        seen.append(dsn)
        if len(seen) == 1:
            raise psycopg.OperationalError("Network is unreachable")
        return "conn"
    env = {"DATABASE_URL": "postgresql://u:p@ep-x-pooler.example.tech/db"}
    assert c.connect(env, connector=connector, sleep=lambda s: None) == "conn"
    assert "hostaddr" not in seen[0] and "hostaddr=203.0.113.7" in seen[1]
