"""Google Sheets + Drive service-account adapter (R2). One job: build the real clients.

Uses GOOGLE_SERVICE_ACCOUNT_JSON and LEAD_SHEET_ID. Every Google call has a 15 s timeout.
- make_sheet_client(): the SheetClient used by sync_bridge, reverse_dnc and csv fallbacks.
- DriveAdapter.can_edit(id): the `drive` object that safety/preflight.check_drive() expects.
"""
import json
import os

import gspread
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.service_account import Credentials

from sync.sheet_client import SheetClient

TIMEOUT_S = 15
SCOPES = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
FILES_URL = "https://www.googleapis.com/drive/v3/files/"
FOLDER_MIME = "application/vnd.google-apps.folder"


def _info(env):
    return json.loads(env["GOOGLE_SERVICE_ACCOUNT_JSON"])


def make_sheet_client(env=None, client_factory=None):
    """SheetClient for the lead spreadsheet, with the 15 s timeout applied."""
    env = os.environ if env is None else env
    factory = client_factory or (lambda info: gspread.service_account_from_dict(info, scopes=SCOPES))
    client = factory(_info(env))
    client.set_timeout(TIMEOUT_S)
    return SheetClient(client.open_by_key(env["LEAD_SHEET_ID"]))


def open_spreadsheet(env, id_key, client_factory=None):
    """gspread Spreadsheet whose id is in env[id_key] (e.g. SENDING_MIRROR_SHEET_ID), 15 s timeout."""
    factory = client_factory or (lambda info: gspread.service_account_from_dict(info, scopes=SCOPES))
    client = factory(_info(env))
    client.set_timeout(TIMEOUT_S)
    return client.open_by_key(env[id_key])


class DriveAdapter:
    """Answers one question for preflight: may the service account edit this Drive item?"""

    def __init__(self, session, timeout=TIMEOUT_S):
        self.session, self.timeout = session, timeout

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        creds = Credentials.from_service_account_info(_info(env), scopes=SCOPES)
        return cls(AuthorizedSession(creds))

    def can_edit(self, resource_id):
        reply = self.session.get(
            FILES_URL + str(resource_id), timeout=self.timeout,
            params={"fields": "mimeType,capabilities(canEdit,canAddChildren)",
                    "supportsAllDrives": "true"})
        if reply.status_code in (403, 404):
            return False
        if reply.status_code != 200:
            raise RuntimeError(f"drive http {reply.status_code}")
        data = reply.json()
        caps = data.get("capabilities") or {}
        if data.get("mimeType") == FOLDER_MIME:
            return bool(caps.get("canAddChildren")) and bool(caps.get("canEdit"))
        return bool(caps.get("canEdit"))


def resource_ids(env=None):
    """Drive ids for the three preflight resources (X6), read from environment variables."""
    env = os.environ if env is None else env
    return {"Extraction Sheet": env.get("LEAD_SHEET_ID"),
            "Screenshots/": env.get("SCREENSHOTS_FOLDER_ID"),
            "Backups/": env.get("BACKUPS_FOLDER_ID")}
