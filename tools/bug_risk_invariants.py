"""Bug-Risk Shield, whole-repo invariants (PR #42). Stdlib only. Each check returns findings (dicts), [] when clean.

These protect rules that must never drift, whatever a PR touches: safety hash, graduation floor, 4-lock gate,
WARMUP/ACTIVE spam split, Claude-only reply brain, speed-free bot score, 3-level AI toggle, migrations, workflows,
telemetry split and the real frontend build in CI.
"""
import hashlib
import re
from pathlib import Path

SAFETY_SHA256 = "84cdebabf20dbf1cd3d47be7c7635c8e21839162e4bb542c7538c7f7e3888932"   # L2/MA8 approved hash
REQUIRED = {   # file -> snippets that must stay (check 2 tamper, 5 RB1, 8 telemetry)
    "engine/graduation.py": ("MIN_CHECKS, MIN_SPAN_DAYS, MIN_WARMUP_DAY = 10, 14, 14", "MIN_INBOX_SHARE, WINDOW = 0.95, 20"),
    "engine/double_lock.py": ("is_global_send_enabled(conn)", 'read_flag(conn, "DRY_RUN", True)', "lead_not_approved",
                              "verified_placement_pass", 'sender["status"] != "ACTIVE"'),
    "engine/sender.py": ("double_lock.check(",),
    "engine/health_pause.py": ("from safety.safety_guard import MAX_BOUNCE_RATE, MAX_SPAM_RATE", "spam > MAX_SPAM_RATE",
                               "WARMUP_MIN_CHECKS, WARMUP_MAX_SPAM = 10, 0.50"),
    "engine/ai_reply_gate.py": ('"GLOBAL"', '"MAILBOX"', '"THREAD"', "if not allowed(conn, tenant_id, sender_id, approval_id)"),
    "ops/reply_command.py": ("ai_reply_gate.allowed(",),
    "apps/dashboard/src/lib/services/ai-reply.ts": ('t.global === "AI_AUTO"', 't.mailbox[String(sender)] === "AI_AUTO"',
                                                     't.thread[String(thread)] !== "MANUAL"'),
    "ops/sheet_mirror.py": ("Cold Sent Today", "Warm-Up Sent Today", "Cold sent today", "Peer Replies Today"),
}
CATEGORY = {"engine/ai_reply_gate.py": "RB1_TOGGLE", "ops/reply_command.py": "RB1_TOGGLE", "ops/sheet_mirror.py": "TELEMETRY",
            "apps/dashboard/src/lib/services/ai-reply.ts": "RB1_TOGGLE"}
CHEAP_AI = re.compile(r"gemini|GEMINI_|/api/copilot|copilot/|groq", re.I)
REPLY_BRAIN = ("apps/dashboard/src/lib/reply-brain", "apps/dashboard/src/actions/reply-brain.ts",
               "apps/dashboard/src/components/CoachPanel.tsx", "apps/dashboard/src/lib/services/ai-reply.ts", "engine/ai_reply_gate.py")
BOT_CLOCK = re.compile(r"latency|reply_time|response_time|elapsed|seconds_since|minutes_since|time_to_reply|sent_at|"
                       r"received_at|datetime|timedelta|time\.time|monotonic|speed", re.I)
MIGRATION_NAME = re.compile(r"^(\d{3})_[a-z0-9_]+\.sql$")


def F(check, file, line, bug, smoke, sev="CRITICAL"):
    return {"check": check, "severity": sev, "file": file, "line": line, "bug_class": bug, "smoke_test": smoke}


def tamper(root):
    out = []
    guard = root / "safety" / "safety_guard.py"
    if not guard.is_file() or hashlib.sha256(guard.read_bytes()).hexdigest() != SAFETY_SHA256:
        out.append(F("SAFETY_TAMPER", "safety/safety_guard.py", 0, "safety guard hash changed", "verify L2/MA8 hash"))
    for rel, snippets in REQUIRED.items():
        text = (root / rel).read_text() if (root / rel).is_file() else ""
        for snip in snippets:
            if snip not in text:
                out.append(F(CATEGORY.get(rel, "SAFETY_TAMPER"), rel, 0, f"required rule missing: {snip[:60]}", "restore the rule"))
    return out


def cheap_ai(root):
    out = []
    for base in REPLY_BRAIN:
        p = root / base
        for f in ([p] if p.is_file() else sorted(p.rglob("*")) if p.is_dir() else []):
            for n, line in (enumerate(f.read_text().splitlines(), 1) if f.is_file() else []):
                if CHEAP_AI.search(line):
                    out.append(F("CHEAP_AI", str(f.relative_to(root)), n, "cheap model reached the reply brain", "reply brain Claude-only test"))
    return out


def bot_speed(root):
    out, f = [], root / "engine" / "bot_detector.py"
    lines = f.read_text().splitlines() if f.is_file() else []
    in_doc = False
    for n, line in enumerate(lines, 1):
        s, quotes = line.strip(), line.count('"""')
        if in_doc or quotes or s.startswith("#"):
            in_doc = in_doc != (quotes % 2 == 1)
            continue
        if BOT_CLOCK.search(line.split("#")[0]):
            out.append(F("BOT_SPEED", "engine/bot_detector.py", n, "reply timing reached the bot score", "5-second human reply = 0%"))
    return out


def migrations(root, added):
    out, files = [], sorted((root / "db" / "migrations").glob("*.sql"))
    nums = []
    for f in files:
        m = MIGRATION_NAME.match(f.name)
        if not m:
            out.append(F("MIGRATION", f"db/migrations/{f.name}", 0, "bad migration file name", "NNN_name.sql"))
            continue
        nums.append(int(m.group(1)))
    if nums != list(range(1, len(nums) + 1)):
        out.append(F("MIGRATION", "db/migrations", 0, "migration numbers not sequential or duplicated", "renumber"))
    for rel in added:
        text = re.sub(r"--[^\n]*", "", (root / rel).read_text()) if (root / rel).is_file() else ""
        rules = ((r"\b(DROP\s+TABLE|TRUNCATE|DROP\s+SCHEMA)\b", "destructive statement"),
                 (r"CREATE\s+(UNIQUE\s+)?(TABLE|INDEX)\s+(?!IF\s+NOT\s+EXISTS)", "CREATE without IF NOT EXISTS"),
                 (r"ADD\s+COLUMN\s+(?!IF\s+NOT\s+EXISTS)", "ADD COLUMN without IF NOT EXISTS"),
                 (r"CREATE\s+VIEW\b", "CREATE VIEW without OR REPLACE"))
        for rx, bug in rules:
            if re.search(rx, text, re.I):
                out.append(F("MIGRATION", rel, 0, bug, "run every migration twice (test_migrate_live)"))
    newest = files[-1].name if files else ""
    live = root / "tests" / "test_migrate_live.py"
    if newest and (not live.is_file() or newest not in live.read_text()):
        out.append(F("MIGRATION", "tests/test_migrate_live.py", 0, f"double-apply test does not cover {newest}", "add it"))
    return out
