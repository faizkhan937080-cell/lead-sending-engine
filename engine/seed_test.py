"""Delayed seed test logger (SD14). One job: record where a test email landed.

A seed test = send to a seed mailbox we control, wait, then look at which folder it reached.
Reading the folder (IMAP) arrives with the reply watcher; this file stores and judges results.
"""
PLACEMENTS = ("PRIMARY", "PROMOTIONS", "SPAM")
DELAY_MINUTES = 30
_SPAM_FOLDERS = ("spam", "junk", "bulk")


def classify_folder(folder_name, gmail_category=None):
    """Map an IMAP folder (and optional Gmail category label) to PRIMARY/PROMOTIONS/SPAM."""
    name = str(folder_name or "").lower()
    if any(word in name for word in _SPAM_FOLDERS):
        return "SPAM"
    if "promotions" in str(gmail_category or "").lower() or "promotions" in name:
        return "PROMOTIONS"
    return "PRIMARY"


def record_placement(conn, sender_id, domain, placement, message_id=None, rescued=False):
    """Store one live check. The same (sender, message) is stored once; a repeat returns None."""
    if placement not in PLACEMENTS:
        raise ValueError("placement must be PRIMARY, PROMOTIONS or SPAM")
    row = conn.execute(
        "INSERT INTO seed_placement_logs (sender_id, domain, placement, message_id, rescued) VALUES (%s, %s, %s, %s, %s) "
        "ON CONFLICT DO NOTHING RETURNING id",
        (sender_id, str(domain).lower(), placement, message_id, bool(rescued))).fetchone()
    return row[0] if row else None


def spam_share(conn, sender_id, last_n=5):
    """(spam count, total) over this sender's most recent tests."""
    rows = conn.execute(
        "SELECT placement FROM seed_placement_logs WHERE sender_id = %s "
        "ORDER BY tested_at_utc DESC, id DESC LIMIT %s", (sender_id, last_n)).fetchall()
    return sum(1 for r in rows if r[0] == "SPAM"), len(rows)
