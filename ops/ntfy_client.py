"""ntfy push client (R5, B8). One job: send alerts to the owner's phone (thin wrapper over ops.ntfy_notifier).

Target = NTFY_TOPIC_URL (full https URL) or NTFY_TOPIC (random 24-character topic on ntfy.sh). Alerts carry short
codes, counts and numeric ids; a reply alert may add the lead's name and company (owner's phone only, never a log).
15 s timeout (R2); a failed or unconfigured push never raises.
"""
from ops import ntfy_notifier
from ops.ntfy_notifier import DEFAULT, URGENT, valid_topic  # noqa: F401  (re-exported for callers and tests)


def notify(title, message, priority=DEFAULT, env=None, opener=None, click=None):
    """Push one alert. Returns True if ntfy accepted it, False on any problem."""
    return ntfy_notifier.send(title, message, priority, env, opener, click)


def urgent(title, message, env=None, opener=None, click=None):
    return notify(title, message, URGENT, env, opener, click)
