"""End-to-end smoke test (OS4). One job: prove Sync -> Safety -> Copy -> Send -> Halt -> Warm-up.

Runs against a throwaway schema in a real Postgres (TEST_DATABASE_URL or DATABASE_URL with
DB_ALLOW_DIRECT=1) and a fake SMTP server. No email is ever delivered.
Usage:  python -m smoke_test.run_smoke
"""
import os
import sys
import uuid
from datetime import datetime, timezone

import psycopg

from db import migrate, vault
from engine import warmup
from engine.sender import run_sender
from smoke_test import fakes
from sync.sync_bridge import run_sync

HEADERS = ["Lead_ID", "Full_Name", "Role_Title", "Company_Name", "Website_Domain", "Email", "Email_Source",
           "Email_Status", "Location_Country", "Other_Extra_Info", "Signal_Category", "Lead_Score"]


def row(n, country="US", score="70"):
    return [f"L{n}", f"Person Smoke{n}", "CMO", f"Smoke Co {n}", f"smoke{n}.example",
            f"p{n}@smoke{n}.example", "Scraped_Direct", "Verified_SMTP_Safe", country,
            "Region=TX|MX=google|MetaPixel=Y|CAPI=N|SpeedMs=2300", "Hiring", score]


class Keep:
    def __init__(self, conn):
        self.conn = conn

    def __call__(self):
        return self

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


def add_sender(conn, key, email, status="ACTIVE", day=0):
    token = vault.encrypt("app-password", key=key)
    return conn.execute(
        "INSERT INTO sender_accounts (email, display_name, provider, auth_type, sender_credentials_enc, "
        "geo_pool, auto_saves_sent, status, daily_limit, warmup_day, verified_placement_pass) VALUES (%s, 'Smoke Sender', 'gmail', "
        "'APP_PASSWORD', %s, 'US', TRUE, %s, 15, %s, TRUE) RETURNING id", (email, token, status, day)).fetchone()[0]


def run_checks(conn):
    """Returns [(name, passed)]."""
    key, results, connect_fn = vault.generate_key(), [], Keep(conn)
    conn.execute("UPDATE system_config SET value = 'false' WHERE key IN ('DRY_RUN', 'APPROVAL_MODE')")
    conn.execute("UPDATE system_config SET value = 'true' WHERE key = 'GLOBAL_SEND_ENABLED'")
    sender_id = add_sender(conn, key, "smoke.sender@gmail.com")
    sheet = fakes.FakeSheet({"Hot_Leads_Ready": [HEADERS, row(1), row(2), row(3), row(4, "Canada")]})
    out = run_sync(connect_fn, sheet, "SMOKE", "Hot_Leads_Ready", resolver=fakes.FakeResolver())
    conn.execute("UPDATE leads SET status = 'APPROVED' WHERE status = 'NEW'")   # the owner approval (PR #25 lock)
    results.append(("sync imported 4, 1 held by country rule", out.get("inserted") == 4 and out.get("held") == 1))

    def halt_after_first(count):                       # flip the kill-switch mid-batch
        if count == 1:
            conn.execute("UPDATE system_config SET value = 'false' WHERE key = 'GLOBAL_SEND_ENABLED'")

    smtp = fakes.FakeSMTPServer(after_send=halt_after_first)
    when = datetime(2026, 3, 10, 15, 0, tzinfo=timezone.utc)
    done = run_sender(connect_fn, sender_id, smtp_factory=smtp, sleep=lambda s: None, now_fn=lambda: when,
                      enforce_window=False, key=key)
    results.append(("exactly one email sent, then kill-switch halt", len(smtp.messages) == 1 and
                    done.get("stopped") == "kill_switch"))
    msg = smtp.messages[0] if smtp.messages else None
    clean = msg is not None and msg.get_content_type() == "text/plain" and msg["X-Mailer"] is None \
        and msg["List-Unsubscribe"] is None and msg["Message-ID"].endswith("@gmail.com>")
    results.append(("plain text, domain-aligned Message-ID, no X-Mailer", clean))
    locked = conn.execute("SELECT count(*) FROM outreach_messages WHERE status = 'SENT'").fetchone()[0]
    results.append(("write-ahead row marked SENT", locked == 1))
    add_sender(conn, key, "warm.one@gmail.com", "WARMUP", 3)
    add_sender(conn, key, "warm.two@gmail.com", "WARMUP", 3)
    sent = []
    warm = warmup.warm_tick(conn, lambda s, m: sent.append(m), when.replace(hour=12, minute=0), env={"WARMUP_HMAC_KEY": "smoke-key"})
    results.append(("warm-up exchanged tokened emails", warm["sent"] > 0 and all(m[warmup.TOKEN_HEADER] for m in sent)))
    return results


def main(url=None):
    url = url or os.environ.get("TEST_DATABASE_URL")
    if not url:
        print("[SMOKE] SKIPPED: set TEST_DATABASE_URL (a throwaway Postgres)")
        return 2
    schema = "smoke_" + uuid.uuid4().hex[:8]
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {schema}")
        conn.execute(f"SET search_path TO {schema}")
        try:
            migrate.run(conn)
            results = run_checks(conn)
        finally:
            conn.execute(f"DROP SCHEMA {schema} CASCADE")
    for name, ok in results:
        print(f"[SMOKE] {'PASS' if ok else 'FAIL'} {name}")
    return 0 if all(ok for _, ok in results) else 1


if __name__ == "__main__":
    sys.exit(main())
