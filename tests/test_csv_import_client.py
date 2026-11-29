import json
from types import SimpleNamespace

import gspread
import pytest

from sync import csv_import as ci
from sync.sheet_client import SheetClient
from tests.helpers import FakeResolver, HEADERS, Tracker, person

RES = FakeResolver({f"co{i}.example": ["aspmx.l.google.com."] for i in range(1, 9)})


def write_csv(path, rows, headers=HEADERS):
    import csv
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        writer.writerows(rows)


def test_csv_import_uses_the_same_pipeline(pg, tmp_path):
    f = tmp_path / "leads.csv"
    write_csv(f, [person(1), person(2), person(1), ["", "", "", "", "", "", "", "", "", "bad-email"]])
    out = ci.import_csv(Tracker(pg), str(f), resolver=RES)
    assert out["inserted"] == 2 and out["updated"] == 1 and out["dead_letter"] == 1 and out["rows"] == 4
    assert pg.execute("SELECT count(*) FROM leads").fetchone()[0] == 2
    assert pg.execute("SELECT row_number FROM sync_dead_letter").fetchone()[0] == 5


def test_csv_reimport_is_safe_and_header_only_file_is_empty(pg, tmp_path):
    f = tmp_path / "leads.csv"
    write_csv(f, [person(1)])
    ci.import_csv(Tracker(pg), str(f), resolver=RES)
    pg.execute("UPDATE leads SET status = 'REPLIED'")
    assert ci.import_csv(Tracker(pg), str(f), resolver=RES)["protected"] == 1
    write_csv(tmp_path / "empty.csv", [])
    assert ci.import_csv(Tracker(pg), str(tmp_path / "empty.csv"), resolver=RES) == {}


def test_csv_main_usage_message(capsys):
    assert ci.main([]) == 2 and "usage" in capsys.readouterr().out


class WS:
    def __init__(self, rows):
        self.rows, self.appended, self.opts = rows, [], None

    def row_values(self, n):
        return self.rows[0]

    def get(self, rng):
        start, end = [int("".join(c for c in p if c.isdigit())) for p in rng.split(":")]
        return self.rows[start - 1:end]

    def col_values(self, n):
        return [r[0] for r in self.rows]

    def append_row(self, row, value_input_option=None):
        self.rows.append(row)

    def append_rows(self, rows, value_input_option=None):
        self.opts = value_input_option
        self.rows.extend(rows)


class Book:
    def __init__(self):
        self.tabs = {"T": WS([["h1", "h2"], ["1", "2"], ["3", "4"], ["5", "6"]])}

    def worksheet(self, name):
        if name not in self.tabs:
            raise gspread.WorksheetNotFound(name)
        return self.tabs[name]

    def add_worksheet(self, title, rows, cols):
        self.tabs[title] = WS([])
        return self.tabs[title]


def test_client_reads_rows_by_range_and_counts():
    c = SheetClient(Book())
    assert c.read_rows("T", 2, 2) == (["h1", "h2"], [["1", "2"], ["3", "4"]])
    assert c.read_rows("T", 4, 5)[1] == [["5", "6"]]
    assert c.row_count("T") == 4


def test_client_creates_missing_tab_with_header_and_appends_raw():
    book = Book()
    c = SheetClient(book)
    c.ensure_tab("New", ["Value", "Type"])
    c.ensure_tab("New", ["Value", "Type"])           # second call does nothing
    assert book.tabs["New"].rows == [["Value", "Type"]]
    c.append_rows("New", [["=HYPERLINK(1)", "email"]])
    assert book.tabs["New"].opts == "RAW"


def test_client_from_env_reads_secrets(monkeypatch):
    seen = {}

    def fake_service_account(info):
        seen["info"] = info
        return SimpleNamespace(open_by_key=lambda key: seen.setdefault("key", key) or "book")

    monkeypatch.setattr(gspread, "service_account_from_dict", fake_service_account)
    c = SheetClient.from_env({"GOOGLE_SERVICE_ACCOUNT_JSON": json.dumps({"a": 1}), "LEAD_SHEET_ID": "ID9"})
    assert seen == {"info": {"a": 1}, "key": "ID9"} and c.spreadsheet == "ID9"
    with pytest.raises(KeyError):
        SheetClient.from_env({})
