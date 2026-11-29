"""Shared fixtures. `pg` = migrated throwaway schema on a real Postgres (TEST_DATABASE_URL)."""
import os
import uuid

import psycopg
import pytest

from db import migrate

URL = os.environ.get("TEST_DATABASE_URL")


class _Keep:
    """Context manager that hands out one shared connection and never closes it."""

    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


@pytest.fixture
def pg():
    if not URL:
        pytest.skip("TEST_DATABASE_URL not set")
    schema = "lse_" + uuid.uuid4().hex[:10]
    with psycopg.connect(URL, autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {schema}")
        conn.execute(f"SET search_path TO {schema}")
        migrate.run(conn)
        conn.schema = schema
        yield conn
        conn.execute(f"DROP SCHEMA {schema} CASCADE")


@pytest.fixture
def pg_factory(pg):
    """connect_fn for code that opens its own short connections (claim-all-then-close)."""
    return lambda: _Keep(pg)


@pytest.fixture
def box(pg):
    """(connection, sender_id): ACTIVE Gmail sender, sending switched on, dry run off."""
    from tests import sender_kit
    from tests.helpers import add_sender
    sender_kit.flags(pg)
    return pg, add_sender(pg, "faiz@gmail.com", key=sender_kit.KEY, daily_limit=15, auto_saves_sent=True)
