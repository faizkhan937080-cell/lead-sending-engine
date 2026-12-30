# CHANGELOG

Append-only PR history. Never edit or delete existing lines; add new entries at the bottom.

## PR #1 - 2026-11-29 - Foundation, 4-file memory, 18-table schema, Fernet vault
- Added 4-file memory system (CLAUDE.md, STATE.md, ARCHITECTURE.md, CHANGELOG.md), SPEC_CHECKLIST.md and the SessionStart hook in .claude/settings.json (AM1-AM4).
- Added CI job `gate`: tools/check_pr_rules.py (STATE/CHANGELOG rule, append-only CHANGELOG, owner approval line for protected files, secret scan) and pytest.
- Added db/migrations/001_init_schema.sql: 18 idempotent tables, RLS (A5), MA2 unique indexes, SD16 suppression tiers, safe system_config defaults, append-only admin_audit_log.
- Added core/logger.py (zero-PII structured logger, 3-field [FAIL] diagnostics).
- Added db/connection.py (pooler + sslmode=require, R2 timeouts, R3 retry 2s/5s/10s, tenant context), db/vault.py (Fernet, G5/X10), db/migrate.py (idempotent runner).
- Added tests for vault, logger, schema SQL, connection, PR rules, repo hygiene and a live Postgres migration test (runs when TEST_DATABASE_URL is set).
- Not in this PR: sending, sync, IMAP, dashboard, safety_guard.py.

## PR #2 - 2026-11-29 - Sync Bridge, Reverse-DNC, Immutable Safety Guard, Multi-Country and DPDP
- Added safety/ core: safety_guard (ceilings, SD3 clamp, read-only module, SHA-256 integrity), country_rules (US/IN/UK allowlist, blocked TLD/phone/area codes, ISO-2 normalizer, UK PECR, India DPDP strict), send_window (US timezones, overlap window, DST, holidays), suppression (global vs tenant, EMAIL vs DOMAIN, SEG detector), company_lock, kill_switch (off-only auto-halt), preflight.
- Added db/erase_lead.py (N1 erasure keeping only the SHA-256) and db/migrations/002_sync_safety.sql.
- Added sync/: header-name mapping, dead letter, 500-row self-healing cursor, dual-key dedup (MA2), protected statuses (S3), 30-day MX cache, Claim-All-Then-Close bridge, CSV fallback, re-verify (X19), reverse-DNC flush with 15K-row tab rotation, .github/workflows/reverse_dnc.yml (off until ENABLE_REVERSE_DNC).
- CLAUDE.md rule 3 now says code may only turn GLOBAL_SEND_ENABLED off, never on.
- B4 defined and ticked: secret scanning + push protection, .env/key blocking, offline backup of keys (owner actions listed in STATE.md).
- Deviation S6: transaction-level advisory lock because session locks do not survive the Neon pooler.
- Tests: 441 pass with a real Postgres, 353 pass and 88 skip without one.
- This PR changes safety/ (protected): the owner adds the standalone approval line before merge.

## PR #3 - 2026-11-29 - Copy engine, clean MIME, walking-skeleton sender, warm-up, adapters, smoke test
- Added adapters/google_drive.py and adapters/reverify_client.py (15 s timeouts); sync_bridge and reverse_dnc now build their Sheet client through the adapter.
- Added copy_engine/ (renamed from copy/ to avoid shadowing Python's stdlib): sanitizer, spintax, templates, followups, offers, footers, schedule, render_guard (L6), composer (3 strict stages), mime_builder.
- Added senders/ (auth_adapter, sender_state) and engine/ (sender loop, selector, gates, prepare, outbox, dispatch, session, warmup, incubation, seed_test).
- Added ops/ntfy_client.py, ops/health_digest.py, .github/workflows/health_digest.yml (off until ENABLE_HEALTH_DIGEST) and smoke_test/run_smoke.py.
- Added db/migrations/003_warmup.sql, config/case_studies.json.example, .env.example names, google-auth and requests pins.
- New lead statuses APPROVED and CONTACTED; kill-switch is read immediately before every SMTP send.
- Tests: 643 pass with a real Postgres, 513 pass and 130 skip without one. safety/ is untouched.

## PR #4 - 2026-11-29 - IMAP reply watcher, approval loop, recovery, Copy_Brain, rollups, Sending Mirror, backups
- Added inbox/ (reply_text, mime_decode, dsn_parser, filters, ooo, classifier, matcher, bounce_handler, pipeline, approval_loop, drafts, approve_send, imap_fetch, collect, imap_watcher): 4-step pipeline, two-string split, referral matching, 30 minute SLA, idempotent approve_and_send.
- Added engine/recovery.py (X15), engine/sticky_hold.py (X11), analytics/ (copy_brain, traffic, health_metrics), ops/ (rollup_and_mirror, sheet_mirror, event_bus), db/backup.py, db/restore_test.py, adapters/drive_files.py, open_spreadsheet in adapters/google_drive.py.
- Added db/migrations/004_inbox.sql (inbox_seen table with RLS, folder watermarks, SOFT_BOUNCE statuses) and workflows imap_watcher.yml, rollup_mirror.yml, backup.yml (all off until their ENABLE_* repo variable is true).
- Changed: Draft carries its angle and outbox stores copy_angle_id; a soft-bounced touch can be written again; follow-up threading ignores archived touches; the selector respects a retry time on first touches; health_digest now sets the tenant context.
- Tests: 831 pass with a real Postgres. safety/ is untouched.

## PR #5 - 2026-11-29 - Sending Dashboard (6 screens) + Copy_Brain picker wire + recovery/warm-up workflow
- Added apps/dashboard (Next.js App Router, Tailwind, pg): Command Center with the 8-check bar, Replies inbox with timeline drawer and actions, Mailboxes, Copy Brain, Pipeline, Records; GET /api/mcp (zero-PII) and /api/senders (masked).
- Added Cloudflare Access JWT check, first-login admin lock, SameSite=Strict cookie + same-origin guard, tenant transaction with RLS, one audit row per action, Fernet encrypt-only sender add after live SMTP/IMAP + DNS checks, lower-only limit clamp.
- Added db/migrations/005_dashboard.sql (dashboard_commands table, inbox and CRM columns, cursor indexes), ops/dashboard_commands.py + command_handlers.py, workflow dashboard_commands.yml (off until ENABLE_DASHBOARD_COMMANDS).
- Added ops/recovery_warmup.py + workflow recovery_warmup.yml (off until ENABLE_WARMUP_RECOVERY); ops/health_probes.py feeds guard/compliance/Drive flags into the rollup.
- Changed: touch 1 now picks its offer with the Copy_Brain 70/20/10 picker among angles that fit the lead's signal; choose_angle only returns angles inside the allowed set. package.json and tsconfig.json are generated by apps/dashboard/scripts/bootstrap.mjs because the gate refuses tracked *.json.
- Tests: 857 Python tests pass with a real Postgres (626 pass, 231 skip without one); dashboard 40 tests, tsc and build clean, 375px overflow 0 on all 6 screens. safety/ is untouched.

## PR #6 - 2026-11-30 - Manual migrate workflow
- Added .github/workflows/migrate.yml (workflow_dispatch only): runs python -m db.migrate on the Neon database and prints the public table count. safety/ is untouched.

## PR #7 - 2026-11-30 - Vercel build alias
- Fixed: next.config.mjs now sets the "@/" webpack alias itself, because the Vercel build could not resolve "@/lib/..." imports. safety/ is untouched.

## PR #8 - 2026-11-30 - Dashboard build packages
- Fixed: tailwindcss, postcss, autoprefixer, typescript and @types/* moved to dependencies in manifest.mjs so the Vercel build finds them. safety/ is untouched.

## PR #9 - 2026-11-30 - Dashboard password login
- Added: optional owner password login (apps/dashboard/src/lib/auth/password-login.ts, /api/login). It only works when DASHBOARD_PASSWORD_HASH and DASHBOARD_SESSION_SECRET are set; Cloudflare Access still works and wins when its header is present. safety/ is untouched.

## PR #10 - 2026-11-30 - Login box style
- Fixed: the password box and Sign in button on the access screen are now visible on the light theme. safety/ is untouched.

## PR #11 - 2026-12-01 - Final polish
- Added: migration 006 (copy_error_reason, subsequence_step), copy_engine/subseq.py, subsequence selection and sending, exact COPY_ERROR reason on Screen 4, tests/test_subsequence.py.
- Changed: hygiene test accepts a well-formed owner approval line; logo colours set to #38B6FF / #FF3131 (official SVG file still to be supplied).

## PR #12 - 2026-12-01 - Health probe env
- Changed: rollup_mirror.yml passes EXPECTED_SAFETY_GUARD_SHA256, BUSINESS_ADDRESS, LEAD_SHEET_ID, SCREENSHOTS_FOLDER_ID, BACKUPS_FOLDER_ID so the dashboard checks L2/M1/X6 can turn green. safety/ untouched.

## PR #13 - 2026-12-02 - State sync
- Changed: STATE.md gets a 'Live state' section (no secret values). No code change.

## PR #14 - 2026-12-02 - Add to Suppression (Screen 6)
- Added: Records form (Domain or Email, tenant scoped) queues ADD_SUPPRESSION; ops/suppression_command.py adds the rule via safety.suppression.add_suppression; admin_audit_log row holds scope + result code only.
- Added: free-mail domains rejected for Domain scope in the form and again in the worker (src/lib/generated/freemail.ts is generated from config/freemail_domains.txt; a test checks they match).
- Migration 007 (idempotent) lets dashboard_commands accept ADD_SUPPRESSION. Command payload holds the value (same RLS-protected database, never logged). Logo not changed: official SVG not supplied. safety/ untouched.

## PR #15 - 2026-12-03 - State sync
- Changed: STATE.md records migration 007 applied, PR #14 deployed, and the secret/variable/workflow audit. No code change.

## PR #16 - 2026-12-03 - Sync, sender and sticky_hold workflows; backup order
- Added: sync.yml (ENABLE_SYNC, every 3h at :30), sender.yml (ENABLE_SENDER, every 30 min, single-flight, 29 min timeout), sticky_hold.yml (ENABLE_STICKY_HOLD, daily 01:00 UTC). Each also has workflow_dispatch and never sets DRY_RUN or GLOBAL_SEND_ENABLED.
- Added: ops/sender_run.py (every ACTIVE mailbox via engine.sender.run_sender, one shared R1 budget) and ops/daily_maintenance.py (X11 sticky_hold + X3/X19 re-verify; re-verify skipped without REVERIFY_API_KEY).
- Changed: backup.yml now always runs the backup job and restore_test has needs: backup, so the monthly restore test never meets an empty Backups/ folder. safety/ untouched.

## PR #17 - 2026-12-03 - Cron schedules and backup order (owner's PR #16 spec)
- Changed: sync.yml daily 00:00 UTC (sync_bridge then reverse_dnc); sender.yml crons 17 13,14,15 and 43 4,5,6 UTC; sticky_hold.yml every 6h at :37. Gates, workflow_dispatch and cancel-in-progress: false unchanged.
- Changed: backup.yml is one job: db.backup always runs first, db.restore_test runs after it on the monthly schedule. Backup files stay flat in Backups/ with the date in the name. safety/ untouched.

## PR #18 - 2026-12-03 - Sender status/cap control and backup 403 reason
- Added: migration 008 + ops/sender_command.py (SET_SENDER) and the Mailboxes status/cap control, clamped to the SD3 ceiling in the page action and in the worker, audited old -> new. DRY_RUN / GLOBAL_SEND_ENABLED stay owner-only (rule 3). safety/ untouched.
- Changed: db.backup overwrites the oldest owner-made lse-backup-slot-N file (Drive bills the file owner), falls back to a new file; Drive errors log a letters-only reason. Lists sort by modifiedTime.

## PR #19 - 2026-12-03 - Copy engine overhaul after test emails landed in Spam
- Changed: first-touch templates (3 structures, US_UK + INDIA), 50-75 words; subjects per offer key (2-4 plain words); "free"/"free of charge" and broken grammar removed from all templates, follow-ups and the warm-up subject; opt-out footers rewritten (no "reply stop"); brand typo "IT COD LAB" -> "IT Code Lab".
- Fixed: CQ2 raw audit text (Pixel/GTM/CAPI) is translated to natural English and parentheticals are dropped; IP4 offer key now comes from the observation sentence only (a tracking signal no longer gets a hiring offer).
- Added: L6 spam words (free, for free, quick question, reply with stop, reply stop), RAW_TECH_PARENTHETICAL code, Email 1 word window 50-75; tests/test_copy_overhaul.py. safety/ untouched; no email sent.

## PR #20 - 2026-12-03 - Cloud bulk mailbox importer
- Added: dashboard "Bulk Add Mailboxes (Multi-Line)" on /fleet (apps/dashboard bulk-parse.ts, bulk-mailboxes.ts, BulkAddMailboxes.tsx, server action bulkAddMailboxes). Each line is checked on its own; failed lines show FAILED (reason) and never stop the rest.
- Added: ops/import_senders_cloud.py + manual workflow import_senders.yml (secret BULK_SENDERS_CSV). Upserts WARMUP, cap clamped by safety_guard, audit BULK_IMPORT_SENDER with no address in the log or audit row.
- No existing workflow, safety/, copy_engine/, IMAP watcher, CLAUDE.md or check_pr_rules.py touched.

## Brain update - 2026-12-03 - Live state refreshed (docs only: mailboxes, flags, PR numbers)

## Brain guide - 2026-12-03 - BRAIN_GUIDE.md added (docs only: how to update the brain, how to start a new chat)

## PR #21 - 2026-12-03 - Different text for every warm-up email
- Added: engine/warmup_text.py (20 subjects, 6 greetings with the peer's first name, openers/middles/closers/sign-offs drawn at random, exact repeats rejected within a round) and tests/test_warmup_text.py.
- Changed: engine/warmup.py uses it (the two fixed bodies and 4 subjects are gone). safety/, copy_engine/ and workflows untouched.

## PR #22 - 2026-12-04 - Live placement recording + auto-pause on spam/bounce breach
- Added: migration 009 (status AUTO_PAUSED; seed_placement_logs.message_id with a unique index), engine/placement_probe.py (IMAP INBOX/Spam read of token-checked warm-up mail, stored once per message), engine/health_pause.py (sweep: spam share of last 20 checks, min 5, over MAX_SPAM_RATE, or 7-day bounce rate, min 20 sends, at MAX_BOUNCE_RATE -> AUTO_PAUSED + admin_audit_log AUTO_PAUSE with reason).
- Changed: ops/recovery_warmup.py runs the probe + sweep every pass (before warm-up); AUTO_PAUSED is engine-owned (ops/sender_command.py, dashboard sender-command.ts, status tone/label).
- safety/safety_guard.py untouched (limits imported only). New tests: test_health_pause, test_placement_probe, runner test.

## PR #23 - 2026-12-04 - Strict graduation gate
- Added: engine/graduation.py (>= 10 live checks over >= 14 days, >= 95% PRIMARY in the latest 20, warmup_day >= 14).
- Removed: warmup.should_graduate with its "fewer than 3 tests passes" and "day 21 always passes" loopholes. Missing data keeps a mailbox in WARMUP. Tests rewritten. safety/ untouched.

## PR #24 - 2026-12-04 - Stateless cloud two-way peer warm-up
- Added: migration 010 (warmup_reply_queue, RLS), engine/jitter.py, engine/warmup_reply.py, ImapBox.rescue (Spam -> INBOX), warmup_text.reply_body, tests/test_warmup_reply.py.
- Changed: engine/placement_probe.py (rescue + queue replies), ops/recovery_warmup.py (due replies sent threaded after the DB session, jitter between logins), recovery_warmup.yml timeout 10 -> 20 min, tests/imap_fake.py.
- safety/ untouched.

## PR #25 - 2026-12-04 - Sending double-lock + docs sync
- Added: migration 011 (sender_accounts.verified_placement_pass), engine/double_lock.py (live flags + APPROVED first-touch lead + ACTIVE mailbox with verified pass, checked right before every SMTP send), graduation.refresh_pass (run by health_pause.sweep every 30 min), tests/test_double_lock.py.
- Changed: engine/sender.py uses the lock; warm-up graduation sets the flag; test kit and smoke test use APPROVED leads + a verified mailbox.
- Fleet state: 5 mailboxes WARMUP (US, cap 5) + sender_1 STANDBY, 0 leads APPROVED, all on GitHub Actions + Neon + Vercel. Drive sending_current_state.md description updated. safety/ untouched.

## Brain update - 2026-12-04 - Live state refreshed (docs only: migrations 009-011 applied on Neon, 0 leads APPROVED)

## Step 0 - 2026-12-04 - migrate workflow fix (schema_migrations tracking)
- Root cause: db.migrate replayed every file; 006 re-added dashboard_commands CHECK without SET_SENDER/ADD_SUPPRESSION and live rows broke it (CheckViolation). Fix: schema_migrations table, each file applied once, live DB baselined through 011 without replay; run(replay=True) keeps the re-run proof in tests. No data touched.

## PR #26 - 2026-12-04 - Pro analytics, live operations feed, mailbox report cards
- Added: migration 012 (ops_events, seed_placement_logs.rescued), engine/ops_events.py (numbers only), dashboard KpiStrip, TrendBars, AngleBoard, OpsFeed, MailboxCard, GraduationMeter, lib/health.ts, lib/cron.ts, lib/workflows.ts, queries analytics / ops / fleet-detail, tests/health.test.ts, tests/analytics.test.ts.
- Changed: recovery_warmup + placement_probe write feed events and rescue flags; home and /fleet pages use the new components. No PII in logs or events. safety/ untouched.

## PR #27 - 2026-12-04 - Master Reply Inbox (Unibox) + ntfy push alerts
- Added: migration 013 (SEND_REPLY command), ops/reply_command.py (threaded human reply from the same mailbox, saved as touch 900+, lead locked HUMAN_HANDOFF), ops/ntfy_notifier.py (NTFY_TOPIC_URL, else NTFY_TOPIC; never raises, never logs the URL), dashboard /inbox with 6 triage tabs, noise filter, SLA badges, 360 drawer, reply box, deal stage picker, ntfy status + Send Test Notification.
- Changed: HUMAN_HANDOFF is protected and never mailed; reply alerts carry lead name/company + the inbox link; all workflows pass NTFY_TOPIC_URL. No PII in logs. safety/ untouched.
- Fixed: tests/test_warmup_reply.py mids() made 3 ids per wanted id, so 1 run in 8 had none that get a reply (flaky gate); now 40.

## PR #28 - 2026-12-04 - Every-2-days full backup + restore readiness
- Added: migration 014 (backup_runs), db/backup_meta.py, ops/restore_verify.py (dry-run), docs/DISASTER_RECOVERY.md, dashboard "Backup status" card (last backup, next in 48 h, slot and size, SHA-256 verified, history).
- Changed: backup.yml cron is `0 2 */2 * *`; the dump now holds Fernet-encrypted sender passwords, warm-up, placement, ops and command tables, a STATE.md snapshot and the schema version; each run is logged in Neon; success push is quiet, failure is urgent. restore_test now fails only on a plain (non-Fernet) credential. safety/ untouched.

## PR #29 - 2026-12-04 - Leads-only /inbox + mailbox control panel
- Added: inbox/lead_gate.py (hard block: List-Unsubscribe, Precedence bulk/list/junk, Auto-Submitted, X-Auto-Response-Suppress, noreply/newsletter/marketing/promo/notifications/updates/mailer-daemon and google.com system senders), migration 015 (one-time idempotent cleanup of saved non-lead replies, count logged as an ops event), migration 016 (PAUSED and REMOVED sender statuses, paused_from), ops/sender_lifecycle.py, dashboard MailboxControlPanel (Pause/Resume, Standby/Warmup, Daily Cap, 2-step Remove).
- Changed: the pipeline no longer saves unknown senders (UNTRACKED is gone); a referral is only guessed from a mail that looks like a reply (threading header or Re:/Fwd:) and passes the hard block. Removing a mailbox wipes its app password, releases pinned leads, keeps history and writes REMOVE_SENDER to the audit log. safety/ untouched.

## PR #30 - 2026-12-04 - Email-client style reply composer + fast dispatch
- Added: dashboard ThreadView (Email 1, follow-ups, lead replies and your replies with From/To/Date/Subject), ReplyComposer (From locked to the pinned mailbox, To pill, CC/BCC, editable subject, body, quick snippets, signature toggle, Send and Retry), lib/delivery.ts (Queued, Sending, Sent at time, Failed + Retry).
- Changed: SEND_REPLY carries subject, cc, bcc; the worker sends with exact In-Reply-To / References, CC as a header and BCC in the envelope only (header injection stripped), and stores the typed subject. Sending a reply wakes the dashboard_commands workflow at once when GITHUB_DISPATCH_TOKEN is set (else the 15-minute schedule). Mailbox app passwords still never reach Vercel. safety/ untouched.

## PR #31 - 2026-12-04 - Copy Studio + detailed Command Center
- Added: migration 017 (copy_angles, copy_templates with RLS, seeded from the code defaults), copy_engine/overrides.py (enabled Neon templates win, unusable ones are skipped, code defaults are the fallback), /copy "Copy Studio" (angle cards with Sent / Replies / Positive %, tabs for Subject Pool, Email 1, Follow-Up 1 Day 3, Follow-Up 2 Day 7 and Footer, add / edit / enable / disable / delete, live preview on a sample or real lead, word meter 45-80, spam-word / placeholder / brace linter that blocks the save), Command Center master status bar, lead funnel, today vs all-time sends, fleet health summary, 8 checks with last-checked time and plain meaning, live feed of the last 20 events.
- Changed: composer.compose takes `custom`, prepare() loads it per email; footers accept an edited opt-out line (the postal address is always added); the new tables are in the backup; the Copy Brain leaderboard and COPY_ERROR queue now sit under the Studio.
- Safety: safety_guard.py untouched; Studio text still passes the L6 render guard on every send; no lead is APPROVED by this PR; audit rows hold ids and kinds only, never template text.

## PR #32 - 2026-12-04 - Instant mailbox remove, dropdown UI, reply templates and sample preview
- Fixed: Remove Mailbox only queued a worker command, so it waited for the next worker run and left warm-up replies behind. It now runs inside the dashboard's own database transaction (password overwritten with the dead token, REMOVED, cap 0, pinned leads freed, pending warm-up replies deleted, `REMOVE_SENDER` audited with codes only). Adding the same address again re-activates the removed row (INCUBATION) instead of stopping at ALREADY_EXISTS.
- Added: portal Dropdown (never clipped by scrolling tables; closes on outside click, Esc, scroll), /fleet table with one Actions menu per row, Add / Go to / Filter / Preview Mode / Angle / Stage header menus, 5 reply templates that sign off with the pinned mailbox's first name, inbox Preview Mode with demo threads for Yashvi, Joni and Tanu (no database, no SMTP), ops/neon_report.py + neon_report workflow (manual, aggregate numbers only).
- Changed: phone-alert status counts as connected when the dashboard (Vercel) or the workers (GitHub secrets) have a target (`ntfy_ok` in the roll-up).

## PR #33 - 2026-12-04 - Free voice + text System AI (read-only)
- Added: floating "Ask System AI" button on every page with a slide-over chat (4 quick prompts, mic, speaker toggle, thumbs up / down), `/api/copilot` (live Neon snapshot of flags, checks, funnel counts, per-mailbox health and graduation, copy angles, SLA counts, last 15 events), `/api/copilot/transcribe` (Groq whisper-large-v3-turbo; the browser's SpeechRecognition when no key), free failover Groq gpt-oss-120b -> gpt-oss-20b -> Gemini 2.5 Flash -> built-in summary (never crashes, works with no key).
- Safety: the snapshot holds counts and first-word mailbox names only; user text, snapshot and prompt are scrubbed of emails, links and secrets and checked again before any provider call; the assistant has no tools and cannot write or send; feedback saves rating and provider only (audit COPILOT_FEEDBACK).
- Env (Vercel): GROQ_API_KEY (primary, console.groq.com), GEMINI_API_KEY (optional fallback).

## PR #34 - 2026-12-04 - Data Moat ML warehouse
- Added: migration 018 with 3 anonymized, schema-versioned, RLS tables (ml_outreach_outcomes, ml_deliverability_snapshots, ml_human_feedback); analytics/ml_capture.py (salted HMAC hashes, idempotent keys, never raises) run after recovery_warmup, sender_run, imap_watcher and rollup_and_mirror; dashboard feedback capture for inbox replies (template + edited flag), copy edits and Copilot thumbs (lib/ml-feedback.ts, scrubbed metadata); Command Center "Data Learning & Moat" card with live PII-free badge; /api/ml-export (JSONL, anonymized columns only); the 3 tables join the 48h backup; docs/DATA_MOAT_SCHEMA.md.
- Safety: no raw email, name, domain, subject or body in any ml_* row; an ML failure never fails sending, warm-up or the mirror; safety/ untouched; 0 leads APPROVED.

## PR #35 - 2026-12-04 - Gemini primary, saved chat, Listen button
- Changed: provider order is Gemini (GEMINI_MODEL, default gemini-2.5-flash, then gemini-2.0-flash), then Groq gpt-oss-120b/20b, then the built-in summary; PII scrubbing unchanged.
- Added: chat history kept in localStorage (key lse_copilot_chat_v1, last 50, hydrated after mount) with a Clear Chat button and quick confirm; a Listen / Stop button under every assistant reply using the free browser speechSynthesis (markdown and links stripped, hi-IN for Devanagari, else en-IN; stops on new play, Clear and close).

## PR #36 - 2026-12-04 - Natural voice, chat polish, agency theme
- Added: /api/copilot/tts (free Edge neural voices en-IN Neerja, hi-IN Swara, en-US Aria; text scrubbed, 1500-char cap, cacheable MP3; 502 fallback flag when unavailable); lib/speech-text.ts (sanitizeForSpeech), speech-voice.ts (best browser voice ranking, avoids David/Zira), speech-player.ts (neural first, silent browser fallback, sentence chunks); Voice Settings popover (style, 0.9x/1x/1.15x); Play/Pause/Stop, Copy and thumbs bar; safe Markdown for AI replies.
- Changed: next/font Plus Jakarta Sans, Inter, JetBrains Mono; unified light theme tokens, styled selects/checkboxes/scrollbars/tables/KPI cards, sticky nav with active pill. tests/test_dashboard_rules.py exempts only lib/copilot/edge-tts.ts from the WebSocket ban (server side, one socket per voice request).
- Safety: dashboard only; no engine, schema or safety/ change; 0 leads APPROVED.
- Added (same PR): Day / Night toggle beside Refresh (lib/theme.ts, ThemeToggle.tsx); CSS-variable palettes (day #F8FAFC/#FFFFFF, night #09090B/#121216), class-based dark mode across all screens, chips, tables, selects, scrollbars and the Copilot drawer; pre-paint boot script avoids a white flash; choice kept in localStorage itcodlab-theme.
## PR #38 - 2026-12-04 - Warm-up ramp, two-way replies, bot detection
- Added: engine/warmup_plan.py (ramp bands, pair cap 2-3, 30-min ticks 1-2 sends with 15-45s jitter, hold on recent spam), warmup_sends ledger, two-turn follow-ups, analytics/warmup_stats.py (Warm-Up Sent Today, Peer Replies Sent Today, Pending Reply Queue, Spam Rescues) in /fleet drawer and the Lead Sending Mirror.
- Added: engine/bot_detector.py + bot_rules.py + bot_actions.py (headers, envelope and body only; a 5-second human reply scores 0%); migration 019 (bot columns on approval_queue, bot_feedback_rules); BotRing, Automated / Bots tab, Confirm Bot / Mark as Human, Approve Referred Contact.
- Changed: recovery_warmup workflow ticks every 30 minutes and chains itself; CHALLENGE_SKIPPED is a protected lead status.
- Safety: safety/safety_guard.py untouched; 0 leads APPROVED; send gates and graduation floor unchanged.
## PR #39 - 2026-12-04 - AI Auto-Reply switches and Claude Reply Brain
- Added: migration 020 (ai_reply_settings, ai_reply_queue); engine/ai_reply_gate.py (GLOBAL and MAILBOX must be AI_AUTO, THREAD on unless set Manual; checked at release and again before SMTP in ops/reply_command.py, result AI_REPLY_OFF); dashboard_commands releases queued replies after the 2-minute undo window.
- Added: AiToggle (global in /inbox top bar, per mailbox in /inbox mailbox bar and /fleet drawer, per thread above the composer), MailboxBar (unread counts, AI ON / Manual pill), via-mailbox badge and stage pill (E1 -> Replied), lib/reply-brain (Claude only: packet, claude, gate, score), CoachPanel with Compile / Polish + Undo, Deep Score, live score ring, Claude Brain Key Pending banner with Copy Full Chronology Packet, sample preview support.
- Safety: the Copilot model is never used for replies; auto-queue needs all five checks; safety/safety_guard.py untouched; 0 leads APPROVED.
## Brain sync v8.0 - 2026-12-04
- STATE.md, BRAIN_GUIDE.md and CHANGELOG.md synced to the v8.0 rules (WU1-WU2, BOT1-BOT5, RB1-RB5). Docs only.
## Audit fix - 2026-12-04 - Inbox mailbox bar
- Fixed: removed mailboxes no longer appear in the /inbox mailbox bar; neon_report now prints placement checks per mailbox and warm-up sends today.
## PR #40 - 2026-12-04 - Separate WARMUP spam rule
- Changed: engine/health_pause.py judges WARMUP spam at 50% after 10 checks (ACTIVE keeps MAX_SPAM_RATE 0.10%); engine/warmup.py throttles a WARMUP mailbox with recent spam to 2-4 fresh mails/day and logs WARMUP_RECOVERY_THROTTLE once a day; dashboard event text added.
- Safety: safety_guard.py and the PR #23 graduation floor untouched; 0 leads APPROVED.
## PR #41 - 2026-12-04 - Resume warm-up mailboxes
- Added: migration 021 moves sameer, shobhit, yashvi, tanu from AUTO_PAUSED to WARMUP (status only) and writes a RESUME_WARMUP audit row each. Owner-approved; dashboard keeps AUTO_PAUSED engine-owned.
## PR #42 - 2026-12-04 - Bug-Risk & Regression Shield + infrastructure hardening (owner spec "PR #41")
- Added: tools/bug_risk_guard.py (+ bug_risk_checks.py, bug_risk_invariants.py): 12 checks (soft-delete leak, safety/graduation/4-lock/spam-split tamper, cheap AI in the reply brain, speed-based bot rule, 3-level toggle, migration safety, workflow hygiene, telemetry mixing, secrets/PII, file size, 0-100 risk score, real frontend build in CI). Called from tools/check_pr_rules.py; ci_gate posts the Bug-Risk Audit Report to the step summary and the PR, pushes ntfy on CRITICAL/HIGH, and now runs dashboard tsc + vitest + next build.
- Added: migration 022 (v_live_senders view with security_invoker, system_risk_alerts, rollup cold_sent_today / warmup_sent_today / warmup_replies_today); ops/risk_sentinel.py + ops/risk_alerts.py (cron stall, stuck queues, auth spikes, mirror drift, post-deploy smoke; auto-resolve; ntfy on new CRITICAL); workflows risk_sentinel.yml and post_deploy_smoke.yml; tools/health_verdict.py, tools/risk_push.py; /api/health/env; Command Center Risk Shield panel with Acknowledge and Re-run Health Check.
- Changed: Bulk Add returns a per-line receipt (line, masked address, ADDED/FAILED, stage, plain reason), never drops a line (26+ = OVER_LIMIT) and audits every line; Cold Sent Today, Warm-Up Sent Today and Peer Replies Today are separate on the Command Center, /fleet and the mirror (Mailbox_Health now exports all 12 columns, was cut at 8); fleet/inbox/overview read v_live_senders; recovery_warmup runs one tick per run (timeout 35, no self-chaining, advisory lock); every workflow has a concurrency lock; apps/cron-dispatcher (free Cloudflare Worker) added.
- Safety: safety/safety_guard.py untouched; graduation floor, 4-lock gate, BOT1, RB1/RB3 and the WARMUP/ACTIVE spam split unchanged and now guarded; 0 leads APPROVED.
APPROVED-BY-FAIZ: 2026-12-04 owner spec "PR #41" asks to wire the Bug-Risk Shield into tools/check_pr_rules.py and ci_gate.yml (frontend build, report, PR comment)
## PR #43 - 2026-12-04 - Fleet drawer numbers
- Fixed: loadFleetDetail compared BIGINT ids (strings from pg) with numbers, so every live drawer showed 0 checks, n/a last warm-up, 0 warm-up sends and no events, and the Command Center graduation line said 0/10 checks. Ids are now compared as numbers; test added.
- Fixed: tests/test_warmup_reply.py share test used random ids and failed ~1 in 300 runs; it now uses 2000 fixed ids.
## PR #44 - 2026-12-04 - P0: true Remove, idempotent re-add, Actions menu scroll (freeze lifted for this PR only, then re-locked)
- Fixed: the Actions dropdown closed itself when the owner scrolled inside it (the global scroll listener fired for the menu's own scroll) and never flipped upward near the bottom edge. New lib/menu-place.ts places it inside the viewport (flips above when short), menu keeps overflow-y-auto + overscroll-contain.
- Changed: Remove now hard-deletes a mailbox that has no outreach_messages/approval history (no ghost row); one with history is archived as before (REMOVED, password wiped). Pending warm-up replies and pinned leads are released in both cases; audit row REMOVE_SENDER records DELETED or REMOVED. Remove and Bulk Add now revalidate /fleet, /inbox and /.
- Changed: adding an address that is REMOVED or still INCUBATION (failed/never started) upserts the same row (new encrypted password, name, pool) instead of "already exists"; a live WARMUP/ACTIVE/paused mailbox is never overwritten.
- Guard: bug_risk_checks SOFT_DELETE now also fails a PR that adds INSERT INTO sender_accounts without ON CONFLICT, or a raw SELECT on sender_accounts without v_live_senders/REMOVED/id filter.
- Tests: vitest menu-place-p0 + remove/re-add DB tests, pytest guard test. safety_guard.py and the graduation floor untouched; 0 leads APPROVED.
- Found while diagnosing (no code bug): dexter was already in WARMUP (first paste worked, the page was stale); simrun was never added.
## PR #45 - 2026-12-05 - Repair: recovery tick COMMIT failure, IMAP heartbeat gap (freeze lifted by the owner for this repair)
- Fixed: recovery_warmup failed on 7 of the last 8 runs after ~8 min with "InternalError: received 2 results from command 'COMMIT'". Cause: PR #42 held a session advisory lock on one pooled connection for the whole tick, which the Neon pooler (PgBouncer transaction mode) does not support (Deviation S6). The failed exit also skipped ml_capture and showed red CI.
- Changed: ops/tick_lease.py (new) = a system_config lease taken and freed in two short transactions, auto-expires after 36 min if a tick dies; ops/recovery_warmup.py uses it and always releases it.
- Changed: apps/cron-dispatcher plan runs imap_watcher every 15 min (was every 2 h, so the dashboard heartbeat R5 went red after 30 min); rollup_mirror stays every 2 h. The owner must paste the new worker.js into the Cloudflare Worker and add the cron.
- Guard: tests/test_pr45_tick_lease.py fails any Python file that uses pg_advisory_lock/pg_try_advisory_lock/pg_advisory_unlock (session level); tests/test_pr45_cron_plan.py fails if imap_watcher runs slower than the 30-min heartbeat limit, if wrangler and worker plans differ, or if more than 5 crons are declared.
- Not changed: safety/, tools/, ci_gate.yml, DRY_RUN, APPROVAL_MODE, GLOBAL_SEND_ENABLED. 0 leads APPROVED.
## PR #48 - 2026-12-05 - Repair: false stale Sheet-sync alarm, silent Drive probe
- Fixed: sync.yml ran daily and succeeded, but the dashboard (S7) showed "Synced 50 h ago" because sync_checkpoints.last_synced_at only moved when new rows arrived. sync/checkpoint.touch_checkpoint now refreshes the time (row and hash unchanged) when a run finds no new rows.
- Changed: ops/health_probes logs the error TYPE (no message, no secrets) when the Drive probe cannot run, so "Could not be checked" (X6) has a reason in the rollup_mirror log. Drive sharing itself is fine: the service account is already Editor on the Extraction sheet, Lead Sending Screenshots and Lead Sending Backups.
- Tests: tests/test_pr48_sync_heartbeat.py. safety/, tools/ and ci_gate.yml untouched.
- Fixed (PR #48): tests/test_backup.py checked that the random Fernet ciphertext does not contain the bytes "old"/"faiz", which failed by chance (~1 in 300 runs, it failed the PR #48 gate once); it now checks the token prefix instead.
## PR #49 - 2026-12-06 - Repair: wrong warm-up day total on the dashboard
- Fixed: Mailboxes and Command Center showed "WARMUP Day n/21" while graduation (engine/graduation.py, GATE.days) needs 14 days and the "Next to graduate" line said n/14. Labels now use GATE.days. tests/test_pr49_day_label.py fails if the dashboard day count and the engine rule ever differ or a number is hard-coded again.
- Note: a mailbox's day counter does not advance on a UTC day when it had recent spam placement (engine/warmup.py `held`); that is by design, not a bug.
## PR #51 - 2026-12-11 - Cron: rollup every 30 min (false CRITICAL "Rollup runner has not run for over 70 minutes")
- Changed: apps/cron-dispatcher worker.js plan + wrangler.toml: rollup_mirror rides the */30 trigger; the 17 */2 trigger is removed (3 triggers now).
- Test: tests/test_pr45_cron_plan.py checks rollup cadence <= 30 min. The Cloudflare Worker code and trigger list must be updated in the dashboard to match.

## PR #52 - 2026-12-30 - DB connect falls back to IPv4 (all workflows failed: "Network is unreachable" to an IPv6 address)
- Changed: db/connection.py ipv4_dsn() + connect() pins hostaddr to the host's IPv4 after the first failed attempt (host name stays for SNI/SSL).
- Test: tests/test_connection.py (pinning, no A record, retry order).

## PR #53 - 2026-12-30 - Stay inside Neon free compute (100 CU-h/month): one shared 30-min wake
- Cause: compute 110 CU-h used by Dec 30, project paused ("exceeded the quota"), every workflow failed from 09:15Z; the 15-min IMAP trigger (PR #45) kept the DB awake.
- Changed: worker.js/wrangler.toml/README (imap_watcher rides the */30 trigger, */15 removed), dashboard R5 limit 30 -> 45 min.
- Test: tests/test_pr45_cron_plan.py (single shared wake), apps/dashboard/tests/pure.test.ts.

## PR #54 - 2026-12-30 - Restore a Drive backup into a new Neon project
- Added: db/restore_load.py (parents-first insert, ON CONFLICT DO NOTHING, identity sequences moved, sending gates never copied), .github/workflows/restore_load.yml (manual).
- Test: tests/test_restore_load.py (backup -> fresh schema round trip, gates stay safe, re-run harmless).

## PR #55 - 2026-12-30 - restore_load batches
- Changed: db/restore_load.py load_table inserts 500 rows per statement (json_populate_recordset). Test: tests/test_restore_load.py.
