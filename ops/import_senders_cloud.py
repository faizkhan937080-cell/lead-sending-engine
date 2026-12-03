"""Cloud bulk mailbox importer (SD3, SD4, G5, DS2). One job: BULK_SENDERS_CSV secret -> sender_accounts (WARMUP).

Runs on a GitHub Actions runner only (import_senders.yml); nothing is read from or written to anyone's PC.
Line format (same as the dashboard box): email | app_password | display_name | region | daily_cap
(a comma also works as the separator). Blank region -> US, blank cap -> 5. Each line is logged in on its own
(SMTP 587 + IMAP 993), the cap is clamped with safety_guard (never edited), the password is Fernet-encrypted,
and one audit row is written per mailbox. The log shows line numbers and codes only: this repo is public,
so an email address or a password must never reach the Actions log.
"""
import imaplib
import json
import os
import re
import smtplib
import sys
from datetime import datetime, timezone

from db import vault
from db.connection import connect, set_tenant_context
from safety.safety_guard import clamp_daily_limit
from senders.auth_adapter import connect_smtp, profile_for

POOLS = ("US", "IN", "UK")
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
MAX_LINES = 500


def parse(text):
    """[(n, dict | None, error | None)] - one entry per non-blank line."""
    out = []
    lines = [ln.strip() for ln in str(text or "").splitlines() if ln.strip()][:MAX_LINES]
    for n, line in enumerate(lines, 1):
        parts = [p.strip() for p in (line.split("|") if "|" in line else line.split(","))]
        parts += [""] * (5 - len(parts))
        email, raw_pw, name, region, cap = parts[:5]
        email, pw, pool = email.lower(), re.sub(r"\s+", "", raw_pw), (region or "US").upper()
        provider = "gmail" if email.endswith("@gmail.com") else "google_workspace"
        if not EMAIL.match(email):
            out.append((n, None, "BAD_EMAIL"))
        elif len(pw) != 16:
            out.append((n, None, f"BAD_PASSWORD_LENGTH_{len(pw)}"))
        elif pool not in POOLS:
            out.append((n, None, "BAD_POOL"))
        elif cap and not cap.isdigit():
            out.append((n, None, "BAD_CAP"))
        else:
            asked = int(cap) if cap else 5
            out.append((n, {"email": email, "password": pw, "name": name[:80] or None, "pool": pool,
                            "provider": provider, "cap": clamp_daily_limit(provider, asked)}, None))
    return out


def live_check(row, smtp_factory=smtplib.SMTP, imap_factory=imaplib.IMAP4_SSL):
    """None when SMTP and IMAP both log in, else SMTP_FAILED / IMAP_FAILED / UNSUPPORTED."""
    try:
        _, imap_host = profile_for(row["provider"], row["email"])
    except Exception:
        return "UNSUPPORTED"
    try:
        connect_smtp(row["email"], row["provider"], row["password"], factory=smtp_factory).quit()
    except Exception:
        return "SMTP_FAILED"
    try:
        box = imap_factory(imap_host, 993, timeout=20)
        box.login(row["email"], row["password"])
        box.logout()
    except Exception:
        return "IMAP_FAILED"
    return None


def save(conn, tenant_id, row, actor):
    """Upsert as WARMUP with the clamped cap; audit result codes only."""
    token = vault.encrypt(row["password"])
    set_tenant_context(conn, tenant_id)
    found = conn.execute("SELECT 1 FROM sender_accounts WHERE email = %s", (row["email"],)).fetchone()
    conn.execute(
        "INSERT INTO sender_accounts (tenant_id, email, display_name, provider, auth_type, sender_credentials_enc, "
        "geo_pool, status, daily_limit) VALUES (%s, %s, %s, %s, 'APP_PASSWORD', %s, %s, 'WARMUP', %s) "
        "ON CONFLICT (email) DO UPDATE SET sender_credentials_enc = EXCLUDED.sender_credentials_enc, "
        "geo_pool = EXCLUDED.geo_pool, display_name = COALESCE(EXCLUDED.display_name, sender_accounts.display_name), "
        "status = 'WARMUP', daily_limit = EXCLUDED.daily_limit, updated_at = now()",
        (tenant_id, row["email"], row["name"], row["provider"], token, row["pool"], row["cap"]))
    meta = {"result": "UPSERTED" if found else "ADDED", "to_status": "WARMUP", "to_cap": row["cap"],
            "timestamp_utc": datetime.now(timezone.utc).isoformat()}
    conn.execute("INSERT INTO admin_audit_log (tenant_id, actor_email, action, target_id, metadata_json) "
                 "VALUES (%s, %s, 'BULK_IMPORT_SENDER', NULL, %s::jsonb)", (tenant_id, actor, json.dumps(meta)))
    return meta["result"]


def run(text, connect_fn=connect, check=live_check, tenant_id="agency_self", actor="import_senders.yml"):
    """[(line number, result code)]; one bad line never stops the others."""
    results = []
    for n, row, err in parse(text):
        if err:
            results.append((n, err))
            continue
        bad = check(row)
        if bad:
            results.append((n, bad))
            continue
        with connect_fn() as conn, conn.transaction():
            results.append((n, save(conn, tenant_id, row, actor)))
    return results


def main(env=None, connect_fn=connect):
    env = os.environ if env is None else env
    text = env.get("BULK_SENDERS_CSV", "")
    if not text.strip():
        print("BULK_SENDERS_CSV is empty: nothing to import")
        return 1
    results = run(text, connect_fn, check=live_check)
    for n, code in results:
        print(f"line {n}: {code}")
    ok = sum(1 for _, c in results if c in ("ADDED", "UPSERTED"))
    print(f"imported {ok} of {len(results)}")
    return 0 if ok == len(results) else 2


if __name__ == "__main__":
    sys.exit(main())
