"""PR #54: a backup loads into a freshly migrated database; the sending gates are never copied."""
import uuid
from datetime import datetime, timezone

import psycopg

from db import backup, migrate, restore_load, vault
from tests.helpers import add_lead, add_sender
from tests.conftest import URL

KEY = vault.generate_key()


def _fresh_schema():
    schema = "lse_" + uuid.uuid4().hex[:10]
    conn = psycopg.connect(URL, autocommit=True)
    conn.execute(f"CREATE SCHEMA {schema}")
    conn.execute(f"SET search_path TO {schema}")
    migrate.run(conn)
    return conn, schema


def test_backup_loads_into_an_empty_database_and_keeps_gates_safe(pg):
    sender_id = add_sender(pg, "warm@gmail.com", key=KEY, daily_limit=5)
    add_lead(pg, "buyer@example.com")
    pg.execute("UPDATE sender_accounts SET warmup_day = 7 WHERE id = %s", (sender_id,))
    pg.execute("UPDATE system_config SET value = 'false' WHERE key = 'DRY_RUN'")
    pg.execute("UPDATE system_config SET value = 'true' WHERE key = 'GLOBAL_SEND_ENABLED'")
    pg.execute("INSERT INTO system_config (key, value) VALUES ('BUSINESS_ADDRESS', 'Nagpur') ON CONFLICT (key) DO UPDATE SET value = 'Nagpur'")
    with pg.transaction():
        raw, manifest = backup.dump(pg, datetime.now(timezone.utc))
    blob = backup.seal(raw, KEY)

    new, schema = _fresh_schema()
    try:
        counts = restore_load.run(lambda: _Cm(new), "agency_self", blob, KEY)
        assert counts["leads"] == 1 and counts["sender_accounts"] == 1
        assert new.execute("SELECT warmup_day FROM sender_accounts").fetchone()[0] == 7
        cfg = dict(new.execute("SELECT key, value FROM system_config").fetchall())
        assert cfg["BUSINESS_ADDRESS"] == "Nagpur"
        assert cfg["DRY_RUN"] == "true" and cfg["GLOBAL_SEND_ENABLED"] == "false"   # owner's gates are not copied
        nid = add_sender(new, "next@gmail.com", key=KEY, daily_limit=5)
        assert nid > sender_id                                                       # sequence moved past loaded ids
        again = restore_load.run(lambda: _Cm(new), "agency_self", blob, KEY)         # re-run is harmless
        assert new.execute("SELECT count(*) FROM leads").fetchone()[0] == 1 and again["leads"] == 1
    finally:
        new.execute(f"DROP SCHEMA {schema} CASCADE")
        new.close()


class _Cm:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False
