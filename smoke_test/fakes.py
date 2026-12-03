"""Test doubles for the smoke test (no network, no real email). One job: fake Sheet, DNS, SMTP."""
from types import SimpleNamespace

import dns.resolver


class FakeSheet:
    """SheetClient stand-in: tabs are lists of rows; row 1 is the header."""

    def __init__(self, tabs):
        self.tabs = {k: [list(r) for r in v] for k, v in tabs.items()}

    def read_rows(self, tab, start_row, limit):
        data = self.tabs[tab]
        return data[0], [list(r) for r in data[start_row - 1:start_row - 1 + limit]]

    def row_count(self, tab):
        return len(self.tabs[tab])

    def ensure_tab(self, tab, header):
        self.tabs.setdefault(tab, [list(header)])

    def append_rows(self, tab, rows):
        self.tabs[tab].extend([list(r) for r in rows])


class FakeResolver:
    """Every domain has a Google MX, so the MX step passes offline."""

    def resolve(self, name, rtype):
        if rtype != "MX":
            raise dns.resolver.NXDOMAIN()
        return [SimpleNamespace(exchange="aspmx.l.google.com.")]


class FakeSMTPServer:
    """smtplib.SMTP replacement that records messages instead of sending them."""

    def __init__(self, after_send=None, fail_with=None):
        self.messages, self.after_send, self.fail_with = [], after_send, fail_with
        self.helo_names = []

    def __call__(self, host, port, timeout=None, local_hostname=None):
        self.helo_names.append(local_hostname)
        return self

    def ehlo(self):
        pass

    def starttls(self):
        pass

    def login(self, user, password):
        if self.fail_with and self.fail_with[0] == "login":
            raise self.fail_with[1]

    def send_message(self, msg, to_addrs=None):
        if self.fail_with and self.fail_with[0] == "send":
            raise self.fail_with[1]
        self.messages.append(msg)
        self.recipients = to_addrs
        if self.after_send:
            self.after_send(len(self.messages))

    def quit(self):
        pass

    def close(self):
        pass
