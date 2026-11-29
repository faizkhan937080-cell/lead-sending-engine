"""ntfy push client (R5, B8). One job: send zero-PII alerts to the owner's phone.

Topic = NTFY_TOPIC (a random 24-character string kept as a secret). Messages carry only a short
code and counts, never an email address or name. 15 s timeout (R2); a failed push never raises.
"""
import os
import re
import urllib.request

TIMEOUT_S = 15
BASE_URL = "https://ntfy.sh/"
URGENT, DEFAULT = 5, 3
_TOPIC_RE = re.compile(r"^[A-Za-z0-9]{24}$")


def valid_topic(topic):
    return bool(_TOPIC_RE.match(str(topic or "")))


def notify(title, message, priority=DEFAULT, env=None, opener=None):
    """Push one alert. Returns True if ntfy accepted it, False on any problem."""
    env = os.environ if env is None else env
    topic = env.get("NTFY_TOPIC")
    if not valid_topic(topic):
        return False
    request = urllib.request.Request(
        BASE_URL + topic, data=str(message)[:500].encode("utf-8"), method="POST",
        headers={"Title": str(title)[:80], "Priority": str(priority)})
    try:
        with (opener or urllib.request.urlopen)(request, timeout=TIMEOUT_S) as reply:
            return 200 <= getattr(reply, "status", 200) < 300
    except Exception:
        return False


def urgent(title, message, env=None, opener=None):
    return notify(title, message, URGENT, env, opener)
