"""Shared test doubles: sheet rows, a fake Google sheet, a fake DNS resolver, a connection tracker."""
from types import SimpleNamespace

import dns.exception
import dns.resolver

HEADERS = [
    "Lead_ID", "Industry_Tag", "Full_Name", "Role_Title", "Department_Track", "Company_Size_Tier",
    "Outreach_Priority", "Company_Name", "Website_Domain", "Email", "Email_Source", "Email_Status",
    "Phone_Number", "LinkedIn_URL", "Location_Country", "Other_Extra_Info", "Source_Platform",
    "Signal_Category", "Exact_Evidence_Snippet", "Website_Audit_Fact", "Source_URL",
    "Person_Fingerprint", "Lead_Score", "QC_Passed_And_Status"]
DEFAULTS = {
    "Lead_ID": "L1", "Industry_Tag": "SaaS", "Full_Name": "Jane Doe", "Role_Title": "CMO",
    "Company_Name": "Acme", "Website_Domain": "acme.example", "Email": "jane@acme.example",
    "Email_Source": "Scraped_Direct", "Email_Status": "Verified_SMTP_Safe",
    "Location_Country": "US", "Other_Extra_Info": "Region=TX|MX=google|MetaPixel=Y|CAPI=N|SpeedMs=2100",
    "Source_Platform": "indeed", "Signal_Category": "Hiring", "Lead_Score": "80"}


def make_row(**cells):
    """One sheet row in HEADERS order; keyword names are header names."""
    values = {**DEFAULTS, **cells}
    return [values.get(h, "") for h in HEADERS]


def person(n, **cells):
    """Row for distinct person n at its own company."""
    base = {"Lead_ID": f"L{n}", "Full_Name": f"Person Number{n}", "Email": f"p{n}@co{n}.example",
            "Website_Domain": f"co{n}.example"}
    return make_row(**{**base, **cells})


class FakeSheet:
    """SheetClient stand-in: tabs are lists of rows, row 1 is the header."""

    def __init__(self, tabs=None, tracker=None):
        self.tabs = {k: [list(r) for r in v] for k, v in (tabs or {}).items()}
        self.tracker = tracker
        self.reads = 0

    def read_rows(self, tab, start_row, limit):
        if self.tracker is not None:
            assert self.tracker.open == 0, "a DB connection was open during a Sheet read"
        self.reads += 1
        data = self.tabs[tab]
        return data[0], [list(r) for r in data[start_row - 1:start_row - 1 + limit]]

    def row_count(self, tab):
        return len(self.tabs[tab])

    def ensure_tab(self, tab, header):
        self.tabs.setdefault(tab, [list(header)])

    def append_rows(self, tab, rows):
        self.tabs[tab].extend([list(r) for r in rows])


class FakeResolver:
    """dnspython Resolver stand-in: domain -> MX hosts; 'broken' domains time out."""

    def __init__(self, mx=None, broken=()):
        self.mx, self.broken, self.calls = mx or {}, set(broken), []

    def resolve(self, name, rtype):
        self.calls.append(name)
        if name in self.broken:
            raise dns.exception.Timeout()
        if name not in self.mx:
            raise dns.resolver.NXDOMAIN()
        return [SimpleNamespace(exchange=host) for host in self.mx[name]]


class Tracker:
    """connect_fn double that counts open sessions around a shared connection."""

    def __init__(self, conn):
        self.conn, self.open, self.opened = conn, 0, 0

    def __call__(self):
        return self

    def __enter__(self):
        self.open += 1
        self.opened += 1
        return self.conn

    def __exit__(self, *exc):
        self.open -= 1
        return False


def add_sender(conn, email, status="ACTIVE", tenant="agency_self", key=None, geo_pool="US", **cols):
    from db import vault
    token = vault.encrypt("pw", key=key or vault.generate_key())
    sid = conn.execute(
        "INSERT INTO sender_accounts (tenant_id, email, display_name, provider, auth_type,"
        " sender_credentials_enc, geo_pool, status) VALUES (%s, %s, 'Faiz Khan', 'gmail', 'APP_PASSWORD',"
        " %s, %s, %s) RETURNING id", (tenant, email, token, geo_pool, status)).fetchone()[0]
    if status == "ACTIVE":                      # PR #25: an ACTIVE test mailbox is verified unless a test says otherwise
        cols.setdefault("verified_placement_pass", True)
    for name, value in cols.items():
        conn.execute(f"UPDATE sender_accounts SET {name} = %s WHERE id = %s", (value, sid))
    return sid


def add_lead(conn, email, tenant="agency_self", **cols):
    cols = {"tenant_id": tenant, "email_lower": email, **cols}
    names = ", ".join(cols)
    marks = ", ".join(["%s"] * len(cols))
    return conn.execute(f"INSERT INTO leads ({names}) VALUES ({marks}) RETURNING id",
                        list(cols.values())).fetchone()[0]
