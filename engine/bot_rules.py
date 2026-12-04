"""Bot feedback rules (PR #38, BOT5). One job: remember the owner's Confirm Bot / Mark as Human verdicts by fingerprint.

A fingerprint is a hash of the technical shape of an automated mail (header proofs + sender domain), never an address.
"""


def lookup(conn, tenant_id, fingerprint):
    """'BOT', 'HUMAN' or None."""
    row = conn.execute("SELECT verdict FROM bot_feedback_rules WHERE tenant_id = %s AND fingerprint = %s",
                       (tenant_id, fingerprint)).fetchone()
    return row[0] if row else None


def learn(conn, tenant_id, fingerprint, verdict):
    """Store or flip the verdict for one fingerprint (the owner's latest word wins)."""
    if verdict not in ("BOT", "HUMAN"):
        raise ValueError("verdict must be BOT or HUMAN")
    conn.execute(
        "INSERT INTO bot_feedback_rules (tenant_id, fingerprint, verdict) VALUES (%s, %s, %s) "
        "ON CONFLICT (tenant_id, fingerprint) DO UPDATE SET verdict = EXCLUDED.verdict, hits = bot_feedback_rules.hits + 1, "
        "updated_at_utc = now()", (tenant_id, fingerprint, verdict))
