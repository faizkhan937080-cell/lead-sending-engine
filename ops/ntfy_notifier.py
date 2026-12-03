"""ntfy push notifier (PR #27). One job: send one push to the owner's phone, never raise, never print the URL.

The target is NTFY_TOPIC_URL (a full https URL from the existing ntfy app), else NTFY_TOPIC (the old 24-character
topic on ntfy.sh). Missing or invalid settings skip quietly. Nothing here logs the URL, a name or a message.
"""
import os
import re
import urllib.request

TIMEOUT_S = 15
BASE_URL = "https://ntfy.sh/"
INBOX_URL = "https://send.itcodlab.com/inbox"
URGENT, HIGH, DEFAULT, LOW = 5, 4, 3, 2
_TOPIC = re.compile(r"^[A-Za-z0-9]{24}$")
_URL = re.compile(r"^https://[A-Za-z0-9.\-]+(:\d+)?/[A-Za-z0-9_\-./]+$")


def valid_topic(topic):
    return bool(_TOPIC.match(str(topic or "")))


def resolve_url(env):
    """The push URL from NTFY_TOPIC_URL, else NTFY_TOPIC; None when neither is usable."""
    url = str(env.get("NTFY_TOPIC_URL") or "").strip()
    if url:
        return url if _URL.match(url) else None
    topic = str(env.get("NTFY_TOPIC") or "").strip()
    if valid_topic(topic):
        return BASE_URL + topic
    return topic if _URL.match(topic) else None


def configured(env=None):
    return resolve_url(os.environ if env is None else env) is not None


def send(title, message, priority=DEFAULT, env=None, opener=None, click=None):
    """True when ntfy accepted the push. False when it is not configured or anything failed."""
    url = resolve_url(os.environ if env is None else env)
    if not url:
        return False
    headers = {"Title": str(title).encode("ascii", "ignore").decode()[:80], "Priority": str(priority)}
    if click:
        headers["Click"] = click
    request = urllib.request.Request(url, data=str(message)[:500].encode("utf-8"), method="POST", headers=headers)
    try:
        with (opener or urllib.request.urlopen)(request, timeout=TIMEOUT_S) as reply:
            return 200 <= getattr(reply, "status", 200) < 300
    except Exception:
        return False
