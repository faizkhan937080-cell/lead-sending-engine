"""PR #42: the 12-check Bug-Risk Shield passes on this repo and catches each kind of violation."""
import shutil
from pathlib import Path

from tools import bug_risk_checks as C, bug_risk_guard as G, bug_risk_invariants as I

ROOT = Path(__file__).resolve().parent.parent
KEEP = ("safety/safety_guard.py", "engine/graduation.py", "engine/double_lock.py", "engine/sender.py", "engine/health_pause.py",
        "engine/ai_reply_gate.py", "ops/reply_command.py", "ops/sheet_mirror.py", "engine/bot_detector.py",
        "apps/dashboard/src/lib/services/ai-reply.ts", "apps/dashboard/src/lib/reply-brain/claude.ts", "tests/test_migrate_live.py")


def copy(tmp):
    for rel in KEEP:
        (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp / rel)
    shutil.copytree(ROOT / "db" / "migrations", tmp / "db" / "migrations")
    shutil.copytree(ROOT / ".github" / "workflows", tmp / ".github" / "workflows")
    return tmp


def edit(tmp, rel, old, new):
    p = tmp / rel
    p.write_text(p.read_text().replace(old, new))


def checks_of(findings):
    return {f["check"] for f in findings if f["severity"] == "CRITICAL"}


def test_the_repo_itself_is_clean():
    assert I.tamper(ROOT) == I.cheap_ai(ROOT) == I.bot_speed(ROOT) == I.migrations(ROOT, []) == []
    assert C.workflows(ROOT) == C.frontend_gate(ROOT) == []


def test_tamper_catches_safety_hash_graduation_spam_split_and_toggle(tmp_path):
    t = copy(tmp_path)
    edit(t, "safety/safety_guard.py", "0.001", "0.01")
    edit(t, "engine/graduation.py", "= 10, 14, 14", "= 5, 7, 7")
    edit(t, "engine/health_pause.py", "= 10, 0.50", "= 10, 0.90")
    edit(t, "engine/ai_reply_gate.py", '"THREAD"', '"THREADS"')
    found = I.tamper(t)
    assert {"SAFETY_TAMPER", "RB1_TOGGLE"} <= checks_of(found)
    assert any("safety_guard" in f["file"] for f in found) and any("graduation" in f["file"] for f in found)


def test_cheap_ai_in_reply_brain_is_blocked(tmp_path):
    t = copy(tmp_path)
    (t / "apps/dashboard/src/lib/reply-brain/claude.ts").write_text('const k = process.env.GEMINI' + '_API_KEY;\n')
    assert checks_of(I.cheap_ai(t)) == {"CHEAP_AI"}


def test_speed_based_bot_rule_is_blocked(tmp_path):
    t = copy(tmp_path)
    with open(t / "engine/bot_detector.py", "a") as f:
        f.write("\n\ndef fast(inbound):\n    return 90 if inbound.reply_" + "latency < 5 else 0\n")
    assert checks_of(I.bot_speed(t)) == {"BOT_SPEED"}


def test_migration_rules(tmp_path):
    t = copy(tmp_path)
    (t / "db/migrations/099_bad.sql").write_text("CREATE TABLE x (id int);\nDROP " + "TABLE y;\n")
    bugs = {f["bug_class"] for f in I.migrations(t, ["db/migrations/099_bad.sql"])}
    assert "migration numbers not sequential or duplicated" in bugs and "destructive statement" in bugs
    assert "CREATE without IF NOT EXISTS" in bugs and any("double-apply" in b for b in bugs)


def test_workflow_hygiene(tmp_path):
    t = copy(tmp_path)
    (t / ".github/workflows/zombie.yml").write_text("jobs:\n  a:\n    runs-on: x\n    timeout-minutes: 345\n    steps:\n"
                                                    "      - run: gh workflow run zombie.yml\n")
    bugs = {f["bug_class"] for f in C.workflows(t) if f["file"].endswith("zombie.yml")}
    assert len(bugs) == 3


def test_diff_checks_soft_delete_secrets_pii_and_telemetry():
    added = {"engine/x.py": [(1, 'conn.execute("SELECT email FROM sender' + '_accounts")')],
             "ops/y.py": [(1, "key = 'sk-" + "ant-" + "A" * 24 + "'"), (2, "print('mailing ' + 'jane" + "@acme.com')")],
             "ops/z.py": [(1, "total = row['daily_sent_utc'] + row['warmup_sent']")],
             "engine/ok.py": [(1, 'conn.execute("SELECT id FROM sender' + '_accounts WHERE status <> \'REMOVED\'")')]}
    lines_of = lambda rel: [t for _, t in added[rel]]
    assert [f["file"] for f in C.soft_delete(added, lines_of)] == ["engine/x.py"]
    assert {f["bug_class"] for f in C.secrets_pii(added)} == {"possible anthropic-key in the diff", "email literal in a log/print line"}
    assert [f["file"] for f in C.telemetry(added)] == ["ops/z.py"]


def test_risk_score_levels():
    assert G.score(["README.md"])[:2] == (0, "LOW")
    assert G.score(["apps/dashboard/src/a.ts", "ops/x.py"])[:2] == (10, "LOW")
    assert G.score(["db/migrations/023_x.sql", "engine/warmup.py"])[1] == "MEDIUM"
    risk, level, smoke = G.score(["safety/safety_guard.py", "db/migrations/1.sql", ".github/workflows/a.yml"] + [f"f{i}" for i in range(6)])
    assert (risk, level) == (100, "HIGH") and smoke


def test_report_is_json_and_markdown_without_secrets():
    r = {"risk_score": 70, "level": "HIGH", "files_changed": 9, "critical": 1, "smoke_tests": ["x"], "checks": {c: "PASS" for c in G.CHECKS},
         "findings": [I.F("SECRET_PII", "ops/y.py", 1, "possible anthropic-key in the diff", "rotate")]}
    md = G.markdown(r)
    assert "Bug-Risk Audit Report: HIGH (70/100)" in md and "`ops/y.py:1`" in md and "sk-" + "ant-A" not in md


def test_p0_guard_flags_insert_without_upsert_and_raw_select():
    ins = "INSERT INTO sender" + "_accounts (email) VALUES (%s)"
    sel = "SELECT email FROM sender" + "_accounts"
    added = {"ops/a.py": [(1, f'conn.execute("{ins}")')], "ops/b.py": [(1, f'conn.execute("{sel} WHERE status = 1")')],
             "ops/c.py": [(1, f'conn.execute("{ins} ON CONFLICT (email) DO UPDATE SET x = 1")')],
             "ops/d.py": [(1, f'conn.execute("{sel.replace("sender_accounts", "v_live_senders")}")')]}
    lines_of = lambda rel: [t for _, t in added[rel]]
    assert sorted(f["file"] for f in C.soft_delete(added, lines_of)) == ["ops/a.py", "ops/b.py"]
