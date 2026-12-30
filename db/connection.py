"""Neon PostgreSQL connection helper (R2, R3, A5). One job: open safe connections.

Neon's -pooler endpoint runs PgBouncer in transaction mode, which does not keep
session-level SET values. So timeouts and the tenant id are applied with
set_config(..., true), i.e. per transaction. Use autocommit=False (the default)
and call set_tenant_context() at the start of every transaction.
"""
import os
import re
import socket
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import psycopg

from core.logger import fail, get_logger

log = get_logger("db.connection")

CONNECT_TIMEOUT_S = 10          # R2: hard connect timeout
STATEMENT_TIMEOUT_MS = 15000    # R2: hard statement timeout
RETRY_DELAYS_S = (2, 5, 10)     # R3: Neon cold-start backoff, 3 retries
_TENANT_RE = re.compile(r"^[a-z0-9][a-z0-9_\-]{0,62}$")


class ConnectionConfigError(RuntimeError):
    """DATABASE_URL missing or unsafe. Messages never contain the URL."""


def build_dsn(env=None):
    """Validate DATABASE_URL and return a DSN with sslmode and connect_timeout.

    Needs a Neon -pooler host and forces sslmode=require. Local/CI Postgres can
    opt out by setting DB_ALLOW_DIRECT=1 (testing only).
    """
    env = os.environ if env is None else env
    raw = (env.get("DATABASE_URL") or "").strip()
    if not raw:
        raise ConnectionConfigError("DATABASE_URL is not set")
    parts = urlsplit(raw)
    if parts.scheme not in ("postgres", "postgresql") or not parts.hostname:
        raise ConnectionConfigError("DATABASE_URL must be a postgresql:// URL")
    direct_ok = env.get("DB_ALLOW_DIRECT") == "1"
    if "-pooler" not in parts.hostname and not direct_ok:
        raise ConnectionConfigError("DATABASE_URL host must be the -pooler endpoint")
    query = dict(parse_qsl(parts.query))
    if not direct_ok or "sslmode" not in query:
        query["sslmode"] = "require"
    query["connect_timeout"] = str(CONNECT_TIMEOUT_S)
    return urlunsplit(parts._replace(query=urlencode(query)))


def ipv4_dsn(dsn, resolver=socket.getaddrinfo):
    """Same DSN pinned to the host's IPv4 address (libpq hostaddr; SNI/SSL keep the host name).

    GitHub runners have no IPv6. When DNS hands back IPv6 only first, connect fails with
    "Network is unreachable"; this is the fallback. Returns None when no IPv4 record exists.
    """
    parts = urlsplit(dsn)
    try:
        info = resolver(parts.hostname, parts.port or 5432, socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        return None
    if not info:
        return None
    query = dict(parse_qsl(parts.query))
    query["hostaddr"] = info[0][4][0]
    return urlunsplit(parts._replace(query=urlencode(query)))


def connect(env=None, *, connector=None, sleep=time.sleep, autocommit=False):
    """Open a connection; retry Neon cold starts after 2s, 5s, 10s (R3)."""
    dsn = build_dsn(env)
    connector = connector or psycopg.connect
    attempts = len(RETRY_DELAYS_S) + 1
    pinned = False
    for attempt in range(1, attempts + 1):
        try:
            return connector(dsn, autocommit=autocommit)
        except psycopg.OperationalError as exc:
            if attempt == attempts:
                fail("db.connection", exc)
                raise
            wait = RETRY_DELAYS_S[attempt - 1]
            log.warning("connect failed, retrying", attempt=attempt, wait_s=wait,
                        error=type(exc).__name__)
            if not pinned:  # first failure: retry over IPv4 (runners have no IPv6)
                v4 = ipv4_dsn(dsn)
                log.warning("ipv4 fallback", found=bool(v4))
                dsn, pinned = v4 or dsn, True
            sleep(wait)


def apply_timeouts(conn):
    """Set the 15s statement timeout for the current transaction (R2)."""
    conn.execute("SELECT set_config('statement_timeout', %s, true)",
                 (str(STATEMENT_TIMEOUT_MS),))


def set_tenant_context(conn, tenant_id):
    """Bind this transaction to one tenant for Row-Level Security (A5)."""
    if not isinstance(tenant_id, str) or not _TENANT_RE.match(tenant_id):
        raise ValueError("invalid tenant_id")
    conn.execute(
        "SELECT set_config('app.current_tenant_id', %s, true), "
        "set_config('statement_timeout', %s, true)",
        (tenant_id, str(STATEMENT_TIMEOUT_MS)))
