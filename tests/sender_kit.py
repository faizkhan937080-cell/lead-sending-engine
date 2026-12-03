"""Shared setup for the sender test files."""
from datetime import datetime, timezone

from db import vault
from engine.sender import run_sender
from smoke_test.fakes import FakeSMTPServer
from tests.helpers import Tracker, add_lead

KEY = vault.generate_key()
NOW = datetime(2026, 3, 10, 15, 0, tzinfo=timezone.utc)      # a Tuesday


def flags(pg, dry="false", approval="false", send="true"):
    for key, value in (("DRY_RUN", dry), ("APPROVAL_MODE", approval), ("GLOBAL_SEND_ENABLED", send)):
        pg.execute("UPDATE system_config SET value = %s WHERE key = %s", (value, key))


def leads(pg, n, score=70, **cols):
    status = cols.pop("status", "APPROVED")          # PR #25: a first cold email needs an APPROVED lead
    return [add_lead(pg, f"p{i}@co{i}.example", full_name=f"Person Number{i}", company_name=f"Co{i}",
                     company_domain=f"co{i}.example", country_iso2="US", state_or_city="NY", lead_score=score,
                     status=status, audit_fact="[SpeedMs=2400]", **cols) for i in range(1, n + 1)]


def go(pg, sid, smtp=None, **kw):
    smtp = smtp or FakeSMTPServer()
    kw = {"sleep": lambda s: None, "now_fn": lambda: NOW, "enforce_window": False, "key": KEY, **kw}
    return run_sender(Tracker(pg), sid, smtp_factory=smtp, **kw), smtp


def rows(pg, sql="SELECT status FROM outreach_messages ORDER BY id"):
    return [r[0] for r in pg.execute(sql).fetchall()]
