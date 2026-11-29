"""Google Sheets adapter (gspread). One job: the few sheet operations the sync code needs.

Auth: service-account JSON in GOOGLE_SERVICE_ACCOUNT_JSON, spreadsheet id in LEAD_SHEET_ID
(both GitHub Secrets). Writes use RAW input so a cell starting with '=' is never a formula.
"""
import json
import os

import gspread


class SheetClient:
    def __init__(self, spreadsheet):
        self.spreadsheet = spreadsheet

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        account = json.loads(env["GOOGLE_SERVICE_ACCOUNT_JSON"])
        return cls(gspread.service_account_from_dict(account).open_by_key(env["LEAD_SHEET_ID"]))

    def read_rows(self, tab, start_row, limit):
        """(headers, rows) for sheet rows start_row .. start_row+limit-1; empty tail trimmed."""
        sheet = self.spreadsheet.worksheet(tab)
        return sheet.row_values(1), [list(r) for r in sheet.get(f"A{start_row}:AZ{start_row + limit - 1}")]

    def row_count(self, tab):
        """Number of used rows (header included), judged by column A."""
        return len(self.spreadsheet.worksheet(tab).col_values(1))

    def ensure_tab(self, tab, header):
        try:
            self.spreadsheet.worksheet(tab)
        except gspread.WorksheetNotFound:
            sheet = self.spreadsheet.add_worksheet(title=tab, rows=15010, cols=len(header))
            sheet.append_row(header, value_input_option="RAW")

    def append_rows(self, tab, rows):
        self.spreadsheet.worksheet(tab).append_rows(rows, value_input_option="RAW")
