"""Sync cursor with self-healing (S4, X1). One job: remember and re-find where we stopped.

last_synced_row is the sheet row number of the last imported row (1 = header only) and
last_row_hash is the hash of that row's cells. If rows were inserted, deleted or sorted above
the cursor, the stored hash no longer sits at that row, so we search the tab for it; if it is
gone we restart from the top (re-importing is safe: upserts are idempotent).
"""
import hashlib

SCAN_CHUNK = 500


def row_hash(values):
    """Stable hash of a row's cells (trailing empty cells ignored)."""
    cells = [str(v).strip() for v in values]
    while cells and not cells[-1]:
        cells.pop()
    return hashlib.sha256("\x1f".join(cells).encode("utf-8")).hexdigest()


def read_checkpoint(conn, sheet_id, tab):
    row = conn.execute(
        "SELECT last_synced_row, last_row_hash FROM sync_checkpoints "
        "WHERE sheet_id = %s AND tab_name = %s", (sheet_id, tab)).fetchone()
    return (max(row[0], 1), row[1]) if row else (1, None)


def write_checkpoint(conn, sheet_id, tab, last_row, last_hash):
    conn.execute(
        """INSERT INTO sync_checkpoints (sheet_id, tab_name, last_synced_row, last_row_hash,
                                         last_synced_at)
           VALUES (%s, %s, %s, %s, now())
           ON CONFLICT (sheet_id, tab_name) DO UPDATE SET last_synced_row = EXCLUDED.last_synced_row,
             last_row_hash = EXCLUDED.last_row_hash, last_synced_at = now()""",
        (sheet_id, tab, last_row, last_hash))


def touch_checkpoint(conn, sheet_id, tab):
    """PR #48: a sync that found no new rows still ran fine; refresh last_synced_at (row and hash stay as they are)."""
    conn.execute("UPDATE sync_checkpoints SET last_synced_at = now() WHERE sheet_id = %s AND tab_name = %s",
                 (sheet_id, tab))


def locate_cursor(client, tab, last_row, last_hash):
    """Row number to continue after. Heals a shifted sheet by finding the remembered row."""
    if last_row <= 1 or not last_hash:
        return 1
    _, rows = client.read_rows(tab, last_row, 1)
    if rows and row_hash(rows[0]) == last_hash:
        return last_row
    position = 2
    while True:
        _, chunk = client.read_rows(tab, position, SCAN_CHUNK)
        if not chunk:
            return 1
        for offset, values in enumerate(chunk):
            if values and row_hash(values) == last_hash:
                return position + offset
        position += len(chunk)
