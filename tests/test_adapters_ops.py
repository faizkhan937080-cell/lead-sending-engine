import json
import urllib.error

import pytest

from adapters import google_drive as gd
from adapters import reverify_client as rc
from ops import health_digest
from tests.helpers import FakeResolver, add_lead, add_sender


class Resp:
    def __init__(self, status=200, data=None):
        self.status_code, self._data = status, data or {}

    def json(self):
        return self._data


class Session:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def get(self, url, **kw):
        self.calls.append((url, kw))
        return self.responses.pop(0)


def test_drive_can_edit_files_and_folders_with_15s_timeout():
    s = Session(Resp(200, {"mimeType": "application/vnd.google-apps.spreadsheet", "capabilities": {"canEdit": True}}),
                Resp(200, {"mimeType": gd.FOLDER_MIME, "capabilities": {"canEdit": True, "canAddChildren": False}}),
                Resp(200, {"mimeType": gd.FOLDER_MIME, "capabilities": {"canEdit": True, "canAddChildren": True}}),
                Resp(404), Resp(403))
    drive = gd.DriveAdapter(s)
    assert [drive.can_edit(i) for i in "abcde"] == [True, False, True, False, False]
    assert all(kw["timeout"] == 15 for _, kw in s.calls) and s.calls[0][0].endswith("/files/a")


def test_drive_server_errors_surface_as_unknown_for_preflight():
    from safety.preflight import check_drive
    out = check_drive(gd.DriveAdapter(Session(Resp(500), Resp(500), Resp(500))), {"Extraction Sheet": "a", "Screenshots/": "b", "Backups/": "c"})
    assert [c.status for c in out] == ["UNKNOWN"] * 3


def test_resource_ids_and_sheet_client_use_the_agreed_secret_names():
    env = {"LEAD_SHEET_ID": "S1", "SCREENSHOTS_FOLDER_ID": "F1", "BACKUPS_FOLDER_ID": "F2"}
    assert gd.resource_ids(env) == {"Extraction Sheet": "S1", "Screenshots/": "F1", "Backups/": "F2"}
    seen = {}

    class Client:
        def set_timeout(self, t):
            seen["timeout"] = t

        def open_by_key(self, key):
            seen["key"] = key
            return "book"

    client = gd.make_sheet_client({"GOOGLE_SERVICE_ACCOUNT_JSON": json.dumps({"a": 1}), "LEAD_SHEET_ID": "S1"},
                                  client_factory=lambda info: Client())
    assert seen == {"timeout": 15, "key": "S1"} and client.spreadsheet == "book"


class Opener:
    def __init__(self, payload=None, error=None):
        self.payload, self.error, self.request, self.timeout = payload, error, None, None

    def __call__(self, request, timeout):
        self.request, self.timeout = request, timeout
        if self.error:
            raise self.error
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


URL = "https://verify.example/v1"


@pytest.mark.parametrize("payload,verdict", [({"status": "valid"}, "valid"), ({"result": "Deliverable"}, "valid"),
                                             ({"status": "invalid"}, "invalid"), ({"status": "risky"}, "unknown"), ({}, "unknown")])
def test_verifier_maps_api_answers(payload, verdict):
    opener = Opener(payload)
    assert rc.HttpVerifier(URL, opener=opener)("a@x.example", "KEY1") == verdict
    assert opener.timeout == 15 and opener.request.get_header("Authorization") == "Bearer KEY1"
    assert "KEY1" not in opener.request.full_url


def test_verifier_requires_https_and_rejects_bad_keys_loudly():
    with pytest.raises(ValueError):
        rc.HttpVerifier("http://verify.example")
    err = urllib.error.HTTPError(URL, 401, "no", {}, None)
    with pytest.raises(rc.VerifierAuthError):
        rc.HttpVerifier(URL, opener=Opener(error=err))("a@x.example", "bad")


@pytest.mark.parametrize("error", [urllib.error.URLError("down"), TimeoutError(), urllib.error.HTTPError(URL, 503, "x", {}, None)])
def test_api_trouble_falls_back_to_local_mx(error):
    ok = FakeResolver({"good.example": ["aspmx.l.google.com."]})
    verifier = rc.HttpVerifier(URL, opener=Opener(error=error), resolver=ok)
    assert verifier("a@good.example", "k") == "unknown"            # never 'valid' without the API
    assert verifier("a@nomx.example", "k") == "invalid"


def test_make_verifier_without_url_is_local_only():
    verifier = rc.make_verifier({}, resolver=FakeResolver({"good.example": ["m."]}))
    assert verifier("a@good.example", "k") == "unknown" and verifier("a@nomx.example", "k") == "invalid"
    assert isinstance(rc.make_verifier({"REVERIFY_API_URL": URL}), rc.HttpVerifier)
