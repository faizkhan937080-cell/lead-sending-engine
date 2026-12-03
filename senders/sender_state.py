"""Sender account state (G4, MA3, L7). One job: credentials, daily counters, pause/cooldown.

All counters use the UTC day (MA3). The daily cap is the lowest of the sender's own limit and the
immutable safety_guard ceiling for its provider (SD3).
"""
from datetime import datetime, timedelta, timezone

from db import vault
from ops import ntfy_client
from safety.safety_guard import clamp_daily_limit
from senders.auth_adapter import THROTTLE_HOURS

_COLS = ("id, tenant_id, email, display_name, provider, auth_type, sender_credentials_enc, geo_pool, "
         "auto_saves_sent, status, daily_limit, daily_sent_utc, counted_utc_date, warmup_day, "
         "verified_placement_pass")


def load_sender(conn, sender_id):
    row = conn.execute(f"SELECT {_COLS} FROM sender_accounts WHERE id = %s", (sender_id,)).fetchone()
    return dict(zip(_COLS.replace(" ", "").split(","), row)) if row else None


def password_of(sender, key=None):
    return vault.decrypt(sender["sender_credentials_enc"], key=key)


def effective_limit(sender):
    return clamp_daily_limit(sender["provider"], sender["daily_limit"])


def sent_today(conn, sender_id, today):
    """Sends counted for this UTC day (rolls the counter over when the day changed)."""
    conn.execute("UPDATE sender_accounts SET daily_sent_utc = 0, counted_utc_date = %s "
                 "WHERE id = %s AND counted_utc_date IS DISTINCT FROM %s", (today, sender_id, today))
    return conn.execute("SELECT daily_sent_utc FROM sender_accounts WHERE id = %s",
                        (sender_id,)).fetchone()[0]


def bump_count(conn, sender_id, delta=1):
    conn.execute("UPDATE sender_accounts SET daily_sent_utc = greatest(daily_sent_utc + %s, 0), "
                 "updated_at = now() WHERE id = %s", (delta, sender_id))


def pause_auth(conn, sender_id, env=None, notifier=ntfy_client.urgent):
    """G4: no retries. Pause now and push one urgent alert (no address in the text)."""
    conn.execute("UPDATE sender_accounts SET status = 'AUTH_PAUSED', updated_at = now() WHERE id = %s",
                 (sender_id,))
    notifier("Sender paused", f"Sender {sender_id} login refused (534/535). Check the app password.",
             env=env)


def cool_down(conn, sender_id, now=None, hours=THROTTLE_HOURS):
    """MA3: 421/454 means Google is throttling us: rest for six hours."""
    until = (now or datetime.now(timezone.utc)) + timedelta(hours=hours)
    conn.execute("UPDATE sender_accounts SET status = 'THROTTLE_COOLDOWN', throttle_until_utc = %s, "
                 "updated_at = now() WHERE id = %s", (until, sender_id))
    return until


def release_cooldowns(conn, now=None):
    """Senders whose cooldown ended go back to ACTIVE."""
    return conn.execute(
        "UPDATE sender_accounts SET status = 'ACTIVE', throttle_until_utc = NULL, updated_at = now() "
        "WHERE status = 'THROTTLE_COOLDOWN' AND throttle_until_utc <= %s RETURNING 1",
        (now or datetime.now(timezone.utc),)).rowcount
