"""PR #5 guardrails for apps/dashboard (design rules, size, safety constants, no browser-to-database)."""
import re
import subprocess
from pathlib import Path

from safety import safety_guard as guard

ROOT = Path(__file__).resolve().parent.parent
DASH = ROOT / "apps" / "dashboard"
SKIP = {"node_modules", ".next"}
BANNED = ("animate-pulse", "animate-ping", "\u25cf")


def files(*suffixes):
    return [p for p in DASH.rglob("*") if p.is_file() and p.suffix in suffixes and not SKIP & set(p.parts)]


def test_every_ts_and_tsx_file_is_under_150_lines():
    long = [f"{p.relative_to(ROOT)}: {len(p.read_text().splitlines())}" for p in files(".ts", ".tsx", ".mjs", ".mts", ".css")
            if len(p.read_text().splitlines()) >= 150]
    assert not long, long


def test_no_pulsing_or_dot_badges_in_the_dashboard():
    hits = [f"{p.relative_to(ROOT)}: {b!r}" for p in files(".ts", ".tsx", ".css", ".mjs") for b in BANNED if b in p.read_text()]
    assert not hits, hits


def test_no_personal_founder_name_in_the_dashboard():
    # The name is built from pieces so this test file does not carry it either.
    name = "fa" + "iz"
    hits = [str(p.relative_to(ROOT)) for p in files(".ts", ".tsx", ".css", ".mjs", ".md") if name in p.read_text().lower()]
    assert not hits, hits


def test_sd3_ts_ceilings_equal_the_python_guard():
    text = (DASH / "src" / "lib" / "limits.ts").read_text()
    assert int(re.search(r"FREE_GMAIL_MAX_COLD_PER_DAY = (\d+)", text).group(1)) == guard.FREE_GMAIL_MAX_COLD_PER_DAY
    assert int(re.search(r"CUSTOM_DOMAIN_MAX_COLD_PER_DAY = (\d+)", text).group(1)) == guard.CUSTOM_DOMAIN_MAX_COLD_PER_DAY
    free = set(re.search(r"FREE = new Set\(\[(.*?)\]\)", text).group(1).replace('"', "").replace(" ", "").split(","))
    custom = set(re.search(r"CUSTOM = new Set\(\[(.*?)\]\)", text).group(1).replace('"', "").replace(" ", "").split(","))
    assert free == set(guard._FREE_PROVIDERS) and custom == set(guard._CUSTOM_PROVIDERS)


def test_browser_code_never_touches_the_database():
    for p in files(".tsx", ".ts"):
        text = p.read_text()
        if text.lstrip().startswith('"use client"'):
            assert not re.search(r"from ['\"](pg|.*lib/db|.*lib/queries)", text), p
            assert "DATABASE_URL" not in text, p


def test_no_polling_or_websockets():
    for p in files(".ts", ".tsx"):
        text = p.read_text()
        if p.name == "edge-tts.ts" and p.parent.name == "copilot":
            # PR #36: one server-side socket per voice request (neural TTS), never in the browser
            assert "setInterval" not in text and "EventSource" not in text, p
            continue
        assert "setInterval" not in text and "WebSocket" not in text and "EventSource" not in text, p


def test_credentials_column_is_never_selected_by_the_dashboard():
    for p in files(".ts", ".tsx"):
        if "tests" in p.relative_to(DASH).parts:
            continue
        if p.name == "senders.ts" and p.parent.name == "services":
            continue                                    # the one INSERT that writes the Fernet token
        if p.name == "sender-remove.ts" and p.parent.name == "services":
            assert "SELECT sender_credentials_enc" not in p.read_text()
            continue                                    # PR #32: write-only, overwrites it with the dead token
        assert "sender_credentials_enc" not in p.read_text(), p


def test_dashboard_json_files_are_generated_not_tracked():
    tracked = subprocess.run(["git", "ls-files", "apps/dashboard"], cwd=ROOT, capture_output=True, text=True).stdout
    assert not [f for f in tracked.splitlines() if f.endswith(".json")]
    assert "apps/dashboard/manifest.mjs" in tracked or not tracked
