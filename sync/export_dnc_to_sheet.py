"""Do_Not_Contact tab rotation (E4). One job: never let a DNC tab grow past 15,000 rows.

Rows go to Do_Not_Contact until it is full, then Do_Not_Contact_2, Do_Not_Contact_3, ...
Append-only: existing rows are never edited or removed.
"""
ROTATION_ROWS = 15000


def tab_name(base, index):
    return base if index == 1 else f"{base}_{index}"


def active_tab(client, base, header):
    """First tab in the rotation with room left (created, with header, if missing)."""
    index = 1
    while True:
        name = tab_name(base, index)
        client.ensure_tab(name, header)
        if client.row_count(name) < ROTATION_ROWS:
            return name
        index += 1


def append_rotating(client, base, header, rows):
    """Append rows across tabs, at most ROTATION_ROWS per tab; returns the tabs written to."""
    used, pending = [], list(rows)
    while pending:
        name = active_tab(client, base, header)
        room = ROTATION_ROWS - client.row_count(name)
        chunk, pending = pending[:room], pending[room:]
        client.append_rows(name, chunk)
        used.append(name)
    return used
