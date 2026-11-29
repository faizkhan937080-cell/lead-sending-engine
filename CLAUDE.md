# CLAUDE.md - lead-sending-engine (non-negotiable rules, read first)

Memory = 4 files that must never drift: CLAUDE.md (rules), STATE.md (live status),
ARCHITECTURE.md (map), CHANGELOG.md (history). STATE.md is auto-shown at session start
(.claude/settings.json). Checklist of what is locked: SPEC_CHECKLIST.md.

## Rules
1. 1 file = 1 job. Every Python file < 150 lines. CLAUDE.md < 60 lines. STATE.md < 80.
2. Zero PII in logs, tests, fixtures, docs, commits. Log only through core/logger.py.
3. Never bypass safety/safety_guard.py. No send path may skip it. Code may only turn
   GLOBAL_SEND_ENABLED off (kill-switch), never on. Never flip DRY_RUN / APPROVAL_MODE in
   code or migrations; only the owner turns sending on.
4. Every code, workflow or config PR MUST update STATE.md AND append to CHANGELOG.md.
5. CHANGELOG.md is append-only. Never edit, reorder or delete existing lines.
6. Protected: safety/, tools/check_pr_rules.py, .github/workflows/ci_gate.yml.
   Changing them needs a standalone CHANGELOG.md line, whole line only:
   `APPROVED-BY-FAIZ: YYYY-MM-DD <reason>`
   Only the owner (Faiz) writes that line. Claude never writes, copies or fakes it.
7. Never commit secrets: .env, *.key, *.pem, tokens, DB URLs, *.json, *.csv, data/.
   Secrets live in GitHub Secrets / env. Sender credentials only via db/vault.py (Fernet).
8. Pin every dependency with == in requirements.txt.
9. Database: tenant tables carry tenant_id + RLS. Call set_tenant_context() at the start of
   each transaction. Migrations must be idempotent (run twice = 0 errors). Never edit an
   applied migration; add 002, 003, ...
10. CI job `gate` (tools/check_pr_rules.py + pytest) must pass. Never skip tests, never
    weaken the gate, never push around it.

## Scope guard
Built: foundation (PR #1), safety + sync (PR #2), copy + sender + warm-up (PR #3), IMAP watcher +
analytics + mirror + backups (PR #4), dashboard apps/dashboard (PR #5). Dashboard rules: no browser-to-DB,
no polling, every action audited, no tracked *.json (run `node scripts/bootstrap.mjs`).

## Commands
- Install: `pip install -r requirements.txt`
- Tests: `python -m pytest`
- Gate locally: `python tools/check_pr_rules.py origin/main`
- Migrate: `python -m db.migrate` (needs DATABASE_URL, a Neon -pooler URL)
- New master key: `python -c "from db.vault import generate_key; print(generate_key())"`

## Every session
1. Read STATE.md (auto-shown). 2. Read the ARCHITECTURE.md part you touch.
3. Work in small files. 4. Update STATE.md, append CHANGELOG.md, tick SPEC_CHECKLIST.md.
5. Run tests + gate before pushing.
