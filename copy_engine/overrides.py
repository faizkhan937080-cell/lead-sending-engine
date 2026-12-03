"""PR #31 Copy Studio runtime. One job: owner-edited templates from Neon, code defaults as the fallback.

load() returns {(angle_key, kind): [body, ...]} for enabled rows only. A row that could break an
email (unknown %placeholder%, unbalanced braces, no text) is skipped here, so the engine never
produces a COPY_ERROR loop because of a bad edit. Any database problem returns {} (pure defaults).
"""
import re

KINDS = ("subject", "email1", "followup1", "followup2", "footer")
PLACEHOLDERS = frozenset({"observation", "why", "offer", "proof", "ask", "company", "area", "cta"})
_PCT = re.compile(r"%([A-Za-z_]+)%")


def problems(body):
    """Plain reason codes for a template body (empty list = usable). Also mirrored in the dashboard editor."""
    text = str(body or "")
    out = []
    if not text.strip():
        out.append("EMPTY")
    if any(m not in PLACEHOLDERS for m in _PCT.findall(text)):
        out.append("UNKNOWN_PLACEHOLDER")
    depth = 0
    for ch in text:
        depth += (ch == "{") - (ch == "}")
        if depth < 0 or depth > 1:
            break
    if depth != 0:
        out.append("BROKEN_BRACES")
    return out


def load(conn, tenant_id):
    try:
        with conn.transaction():
            rows = conn.execute(
                "SELECT t.angle_key, t.kind, t.body FROM copy_templates t JOIN copy_angles a "
                "ON a.tenant_id = t.tenant_id AND a.angle_key = t.angle_key "
                "WHERE t.tenant_id = %s AND t.enabled AND a.enabled ORDER BY t.id", (tenant_id,)).fetchall()
    except Exception:
        return {}
    found = {}
    for angle, kind, body in rows:
        if kind in KINDS and not problems(body):
            found.setdefault((angle, kind), []).append(body)
    return found


def pick(custom, angle, kind):
    """Bodies for this angle; email/follow-up/footer fall back to the shared 'default' angle; subjects never do."""
    if not custom:
        return []
    own = custom.get((angle, kind))
    if own or kind == "subject":
        return own or []
    return custom.get(("default", kind)) or []
