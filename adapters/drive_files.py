"""Drive file transfer (X20, B8). One job: upload, list and download backup files in one Drive folder.

Uses the service-account AuthorizedSession from adapters.google_drive. Small calls use the 15 s rule (R2);
moving the file body itself gets 120 s.
"""
import json

LIST_TIMEOUT_S, BODY_TIMEOUT_S = 15, 120
FILES = "https://www.googleapis.com/drive/v3/files"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"


def upload(session, folder_id, name, data, mime="application/octet-stream"):
    """Create one file inside folder_id; returns its Drive id."""
    meta = json.dumps({"name": name, "parents": [folder_id]})
    boundary = "lse-boundary-7d3f"
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{meta}\r\n"
            f"--{boundary}\r\nContent-Type: {mime}\r\n\r\n").encode() + data + f"\r\n--{boundary}--".encode()
    reply = session.post(UPLOAD, params={"uploadType": "multipart", "supportsAllDrives": "true"}, data=body,
                         headers={"Content-Type": f"multipart/related; boundary={boundary}"}, timeout=BODY_TIMEOUT_S)
    if reply.status_code not in (200, 201):
        raise RuntimeError(f"drive upload http {reply.status_code}")
    return reply.json()["id"]


def list_files(session, folder_id, prefix=""):
    """[{id, name, size}] newest first, names starting with prefix."""
    query = f"'{folder_id}' in parents and trashed = false" + (f" and name contains '{prefix}'" if prefix else "")
    reply = session.get(FILES, params={"q": query, "orderBy": "createdTime desc", "pageSize": 50,
                                       "fields": "files(id,name,size)", "supportsAllDrives": "true",
                                       "includeItemsFromAllDrives": "true"}, timeout=LIST_TIMEOUT_S)
    if reply.status_code != 200:
        raise RuntimeError(f"drive list http {reply.status_code}")
    return [f for f in reply.json().get("files", []) if f["name"].startswith(prefix)]


def download(session, file_id):
    reply = session.get(f"{FILES}/{file_id}", params={"alt": "media", "supportsAllDrives": "true"},
                        timeout=BODY_TIMEOUT_S)
    if reply.status_code != 200:
        raise RuntimeError(f"drive download http {reply.status_code}")
    return reply.content
