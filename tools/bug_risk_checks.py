"""Bug-Risk Shield, diff + workflow checks (PR #42). Stdlib only. Each check returns findings (dicts).

`added` maps a changed file to [(line_number, text)] of the lines this PR adds; `lines_of` reads the new file.
"""
import re

from tools.bug_risk_invariants import F

CODE = (".py", ".ts", ".tsx", ".sql", ".js", ".mjs")
SENDER_SQL = re.compile(r"\b(FROM|JOIN|UPDATE)\s+sender_accounts\b", re.I)
SENDER_INSERT = re.compile(r"\bINSERT\s+INTO\s+sender_accounts\b", re.I)
SENDER_SELECT = re.compile(r"\bSELECT\b[^;]*\bFROM\s+sender_accounts\b", re.I)
SELECT_SAFE = re.compile(r"REMOVED|v_live_senders|\bid\s*=|\bid\s+IN\b|ANY\(|risk-ok", re.I)
SENDER_SAFE = re.compile(r"REMOVED|v_live_senders|\bstatus\b|\bid\s*=|\bid\s+IN\b|ANY\(|email\s*=|lower\(\$?\w*\)|risk-ok", re.I)
SECRETS = {"google-key": r"AIza[0-9A-Za-z_\-]{30,}", "anthropic-key": r"sk-ant-[A-Za-z0-9_\-]{16,}",
           "github-token": r"ghp_[A-Za-z0-9]{30,}", "github-pat": r"github_pat_[A-Za-z0-9_]{30,}",
           "db-url-password": r"postgres(?:ql)?://[^\s:/@'\"]+:(?!PASSWORD|\*|<|\$|\{)[^\s@'\"]{4,}@",
           "private-key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----"}
LOG_CALL = re.compile(r"\bprint\(|\blog\.\w+\(|console\.(log|error|warn|info)\(|logger\.\w+\(")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SAFE_DOMAIN = re.compile(r"@([\w.-]+\.)?(example|invalid|test)(\.\w+)?$|noreply@anthropic\.com$", re.I)
COLD = re.compile(r"daily_sent_utc|emails_sent_today|cold_sent|sentToday")
WARM = re.compile(r"warmup_sent|wuSent|warmup_replies|peer_replies|peerReplies")
SKIP = ("tests/", "apps/dashboard/tests/", "db/migrations/", "tools/bug_risk")


def soft_delete(added, lines_of):
    out = []
    for rel, rows in added.items():
        if not rel.endswith(CODE) or rel.startswith(SKIP):
            continue
        text = lines_of(rel)
        for n, line in rows:
            window = " ".join(text[n - 1:n + 6])
            if SENDER_INSERT.search(line) and not re.search(r"ON\s+CONFLICT|risk-ok", window, re.I):
                out.append(F("SOFT_DELETE", rel, n, "INSERT INTO sender_accounts without ON CONFLICT upsert (re-adds say 'already exists')", "add ON CONFLICT (email) DO UPDATE"))
            elif SENDER_SELECT.search(line) and not SELECT_SAFE.search(window):
                out.append(F("SOFT_DELETE", rel, n, "raw SELECT on sender_accounts can show REMOVED/ghost rows", "read v_live_senders"))
            elif SENDER_SQL.search(line) and not SENDER_SAFE.search(window):
                out.append(F("SOFT_DELETE", rel, n, "query may include REMOVED mailboxes", "use v_live_senders or status <> 'REMOVED'"))
    return out


def secrets_pii(added):
    out = []
    for rel, rows in added.items():
        for n, line in rows:
            for label, rx in SECRETS.items():
                if re.search(rx, line):
                    out.append(F("SECRET_PII", rel, n, f"possible {label} in the diff", "remove it and rotate the key"))
            if LOG_CALL.search(line) and not rel.startswith(SKIP):
                if any(not SAFE_DOMAIN.search(e) for e in EMAIL.findall(line)):
                    out.append(F("SECRET_PII", rel, n, "email literal in a log/print line", "log a masked id instead"))
    return out


def telemetry(added):
    out, cold, warm = [], COLD.pattern, WARM.pattern
    mixed = re.compile(rf"({cold})[^\n]*?\+(?!=)[^\n]*?({warm})|({warm})[^\n]*?\+(?!=)[^\n]*?({cold})")
    for rel, rows in added.items():
        for n, line in rows:
            if not rel.startswith(SKIP) and mixed.search(line):
                out.append(F("TELEMETRY", rel, n, "cold and warm-up send counts added together", "show them as separate numbers"))
    return out


def workflows(root):
    out = []
    for f in sorted((root / ".github" / "workflows").glob("*.yml")):
        rel, text = f".github/workflows/{f.name}", f.read_text()
        jobs = len(re.findall(r"^\s+runs-on:", text, re.M))
        limits = [int(x) for x in re.findall(r"timeout-minutes:\s*(\d+)", text)]
        if len(limits) < jobs or any(x > 35 for x in limits):
            out.append(F("WORKFLOW", rel, 0, "every job needs timeout-minutes <= 35", "set timeout-minutes"))
        if "concurrency:" not in text or "cancel-in-progress: false" not in text:
            out.append(F("WORKFLOW", rel, 0, "missing concurrency lock (cancel-in-progress: false)", "add concurrency"))
        if re.search(rf"gh workflow run\s+{re.escape(f.name)}|workflows/{re.escape(f.name)}/dispatches", text):
            out.append(F("WORKFLOW", rel, 0, "workflow re-dispatches itself (zombie loop)", "use the external cron dispatcher"))
    return out


def sizes(root, changed):
    out = []
    for rel in changed:
        p = root / rel
        if rel.endswith((".py", ".ts", ".tsx", ".js", ".mjs")) and p.is_file() and "node_modules" not in rel:
            if len(p.read_text().splitlines()) >= 150:
                out.append(F("FILE_SIZE", rel, 0, "file has 150+ lines (R07)", "split the file"))
    state = root / "STATE.md"
    if state.is_file() and len(state.read_text().splitlines()) >= 80:
        out.append(F("FILE_SIZE", "STATE.md", 0, "STATE.md has 80+ lines", "condense STATE.md"))
    return out


def frontend_gate(root):
    text = (root / ".github" / "workflows" / "ci_gate.yml").read_text() if (root / ".github/workflows/ci_gate.yml").is_file() else ""
    need = ("node scripts/bootstrap.mjs", "npx tsc --noEmit", "npm test", "npm run build")
    return [F("FRONTEND_BUILD", ".github/workflows/ci_gate.yml", 0, f"CI is missing `{s}`", "add the dashboard build job")
            for s in need if s not in text]
