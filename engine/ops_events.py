"""Operations feed (PR #26). One job: write one numeric event row the dashboard shows live.

Only a workflow name, a kind word, an optional sender id and a count are stored: never an address or text.
"""


def emit(conn, workflow, kind, n=0, sender_id=None, tenant_id="agency_self"):
    conn.execute("INSERT INTO ops_events (tenant_id, workflow, kind, sender_id, n) VALUES (%s, %s, %s, %s, %s)",
                 (tenant_id, workflow, kind, sender_id, int(n)))
