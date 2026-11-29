# lead-sending-engine

Standalone, multi-tenant outbound lead-sending engine (Neon PostgreSQL, Python).

Read `STATE.md` for live status, `ARCHITECTURE.md` for the map, `CLAUDE.md` for the rules.

Setup: `pip install -r requirements.txt`, copy `.env.example` to `.env`, then `python -m db.migrate`.
Tests: `python -m pytest`.
