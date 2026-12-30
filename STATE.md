# STATE.md - live status (update in every code/workflow/config PR)

Last updated: 2026-12-30 17:55 IST | Branch: main (see 'Live state' at the end)

## Status
- PR #1 Foundation, PR #2 Sync + Safety (waits for the owner approval line), PR #3 Copy + Sender +
  Warm-up: BUILT.
- PR #4 IMAP reply watcher + approval loop + recovery + Copy_Brain + rollups + Sending Mirror +
  backups: BUILT. 831 tests pass with a real Postgres (608 pass, 223 skip without one).
  PR #4 does not touch safety/, so it needs no new approval line.
- PR #5 Sending Dashboard (apps/dashboard, 6 screens) + 2 backend wires: BUILT. Python: 857 tests pass with a real
  Postgres (626 pass, 231 skip without one). Dashboard: 40 tests, `tsc --noEmit` and `npm run build` clean. Nothing sends until the owner turns
  GLOBAL_SEND_ENABLED on and sets DRY_RUN=false.

## What works now
- apps/dashboard (send.itcodlab.com, Cloudflare Access): Command Center + 8 checks, Replies, Mailboxes,
  Copy Brain, Pipeline, Records. Server-only DB access with RLS, audit row per action, no polling.
  `node scripts/bootstrap.mjs` writes package.json/tsconfig.json (the gate refuses tracked *.json). See its README.
- `python -m ops.dashboard_commands` (dashboard_commands.yml, off until ENABLE_DASHBOARD_COMMANDS=true):
  runs queued Approve & Send, DNC sheet sync, Sync Now, Forget lead. `python -m ops.recovery_warmup`
  (recovery_warmup.yml, off until ENABLE_WARMUP_RECOVERY=true): stuck-send recovery + warm-up rounds.
- Copy: touch 1 picks the offer with Copy_Brain 70/20/10 among angles that fit the lead's signal (IP4).
- `python -m inbox.imap_watcher`: one cycle for every mailbox (workflow imap_watcher.yml, every 10 min,
  off until ENABLE_IMAP_WATCHER=true). Replies become approval_queue items (30 min SLA, Gmail Draft with
  2 slots, priority-5 push). Opt-outs and hard bounces suppress at once. Nothing is auto-sent.
- inbox.approve_send.approve_and_send(connect, tenant, action_uuid, expected_msg_id): the dashboard / owner
  action. Safe to click twice; refuses when sending is off, the address is suppressed or you already replied.
- PR #16 workflows, all off until their variable is true: sync.yml (ENABLE_SYNC, daily 00:00 UTC, sync_bridge then reverse_dnc), sender.yml (ENABLE_SENDER, cron 17 13,14,15 + 43 4,5,6 UTC = US and India mornings, `python -m ops.sender_run`: every ACTIVE mailbox, one shared 25-min budget, DRY_RUN/kill-switch/L1-L9/M3 stay inside run_sender), sticky_hold.yml (ENABLE_STICKY_HOLD, every 6h at :37, `python -m ops.daily_maintenance`: X11 + X3/X19 re-verify, skipped without REVERIFY_API_KEY). engine.recovery.reconcile runs in recovery_warmup.yml.
- `python -m ops.rollup_and_mirror` (hourly workflow, off until ENABLE_ROLLUP_MIRROR=true): refreshes
  dashboard_daily_rollups + Copy_Brain, writes the 4 zero-PII tabs to SENDING_MIRROR_SHEET_ID in one call.
- `python -m db.backup` (Sundays; on the 1st the same job runs it first, then `python -m db.restore_test`), off until ENABLE_BACKUP=true.
- Earlier: smoke test `python -m smoke_test.run_smoke`, sender, warm-up, health digest (ENABLE_HEALTH_DIGEST).

## Safe defaults (system_config seed)
GLOBAL_SEND_ENABLED=false, DRY_RUN=true, APPROVAL_MODE=true, REPLY_MODE=APPROVAL,
INDIA_DPDP_STRICT_MODE=false. Code may only switch GLOBAL_SEND_ENABLED off.

## GitHub Secrets (+ = new in PR #4)
DATABASE_URL, FERNET_MASTER_KEY, EXPECTED_SAFETY_GUARD_SHA256, GOOGLE_SERVICE_ACCOUNT_JSON, LEAD_SHEET_ID,
REVERIFY_API_KEY, REVERIFY_API_URL, NTFY_TOPIC, NTFY_TOPIC_URL, WARMUP_HMAC_KEY, SCREENSHOTS_FOLDER_ID, BACKUPS_FOLDER_ID,
+ SENDING_MIRROR_SHEET_ID (the "Lead Sending Mirror" Google Sheet; share it with the service account).
Optional: BUSINESS_ADDRESS="Line one|Line two", CASE_STUDIES_PATH, TENANT_ID (default agency_self).
Repo variables: ENABLE_REVERSE_DNC, ENABLE_HEALTH_DIGEST, + ENABLE_IMAP_WATCHER, + ENABLE_ROLLUP_MIRROR, + ENABLE_BACKUP, + ENABLE_WARMUP_RECOVERY, + ENABLE_DASHBOARD_COMMANDS, + ENABLE_SYNC, + ENABLE_SENDER, + ENABLE_STICKY_HOLD.
Dashboard env names: apps/dashboard/.env.example (CF_ACCESS_TEAM_DOMAIN, CF_ACCESS_AUD, DASHBOARD_ADMIN_EMAIL, ...).

## Owner to-do (outside code)
1. Push branches; add the PR #2 approval line yourself (rule 6); merge when `gate` is green.
2. Create the Lead Sending Mirror sheet, put its id in SENDING_MIRROR_SHEET_ID, share with the service account.
3. Turn on the ENABLE_* variables one by one, watcher first. Check Gmail has IMAP enabled for each mailbox.
4. Keep the Bitwarden copy of FERNET_MASTER_KEY: backups are encrypted with it.
5. Earlier to-dos still open: NTFY_TOPIC app, config/case_studies.json, BUSINESS_ADDRESS, REVERIFY_API_URL.

## Known gaps / notes
- Backups are Fernet-encrypted (needs FERNET_MASTER_KEY to read) and never contain sender credentials.
- restore_test checks decrypt + counts + checksum; it does not load the data into a database.
- UNCERTAIN replies also stop follow-ups (safer than the spec). Until a first angle has 30 sends the offer
  stays signal-driven. Incubation promotion (engine.incubation) still has no scheduled workflow; Sent-folder IMAP APPEND (E5) is not wired in sender_run (Gmail auto-saves).
- Dashboard: kill-switch is OFF-only (rule 3). The CI gate does not run the dashboard build/tests (ci_gate.yml is protected): run them locally.
- A mailbox that does not auto-save Sent can not be recovered automatically (rows stay locked, shown in
  System_Problems_Log). Drafts left in Gmail Drafts after approval are not deleted.
- Live IMAP, Drive upload and Sheets export are untested against real services (fakes only).
- Earlier: package is copy_engine/ (not copy/); case_studies.json is git-ignored; SHEET_CLAUDE needs pre-written copy.
- PR #6-#10 (details in CHANGELOG): `migrate` workflow (manual run, prints table count); Vercel build fixes ("@/" alias, build packages as dependencies); optional owner password login (scrypt hash + 12h cookie); login styling.

## Live state - 2026-12-03 22:30 IST (read this first; no secret values are recorded anywhere in this file) Warm-up spam rule (PR #40): WARMUP mailboxes stay WARMUP at 2-4 sends/day when spam > 0% (event WARMUP_RECOVERY_THROTTLE) and are AUTO_PAUSED only after >=10 checks with spam > 50% (or bounce/auth breach); ACTIVE keeps the strict 0.10% guard. Graduation floor unchanged.
- Repo: [PR #52 (2026-12-30): db.connection retries over IPv4 (libpq hostaddr, host kept for SNI) after the first failed connect; fixes all workflows failing with 'Network is unreachable' on IPv6-only DNS answers] [PR #51 (2026-12-11): rollup_mirror cron every 30 min (was 2 h, false CRITICAL CRON_STALL); Cloudflare Worker + trigger list must be updated to match] [PR #50 (2026-12-10): held warm-up days still advance warmup_day; ramp jump after a hold is an open risk] [PR #49 (2026-12-06): dashboard shows WARMUP Day n/14 (was /21; graduation needs 14 days)] [PR #48 (2026-12-05): an empty sheet sync refreshes sync_checkpoints.last_synced_at (dashboard S7 no longer shows a false 'synced 50 h ago'); the Drive probe logs why it could not run] [PR #45 (2026-12-05): recovery tick uses ops/tick_lease.py (no session advisory lock, fixes COMMIT 'received 2 results'); Cloudflare cron plan runs imap_watcher every 15 min (owner must redeploy the Worker); tests block session locks and a slow imap cron] [Brain v8.0 rules in BRAIN_GUIDE.md; open: OPEN-10..15 live proof, ANTHROPIC_API_KEY and ML_HASH_SALT unset] PRs #1-#36 and #38 merged (GitHub #37), PR #39 merged (GitHub #38, migration 020 applied) (3-level AI Auto-Reply / Manual toggles global+mailbox+thread, Neon ai_reply_settings, backend hard-block, 2-min undo queue ai_reply_queue, lib/reply-brain Claude-only (ANTHROPIC_API_KEY + CLAUDE_REPLY_MODEL, default claude-sonnet-4-5; no key = pending banner + Copy Chronology Packet), 5-check auto-queue gate, coach + 0-100 score ring, migration 020) (PR #38 (warm-up ramp 4-6/8-12/14-18/20-25 per day in 30-min ticks, pair cap 2-3, two-way replies 35-45% + 15-20% follow-ups, \Seen/\Flagged/Spam rescue; engine/bot_detector.py never uses reply speed, 95+ = confirmed bot -> Automated / Bots tab, migration 019, applied) (PR #36: dashboard-only voice + theme: /api/copilot/tts neural MP3 (edge-tts.ts, falls back to browser voice), Voice Settings, markdown replies, Plus Jakarta/Inter/JetBrains fonts, unified theme with Day/Night toggle next to Refresh, key itcodlab-theme) (PR #35: Copilot uses Gemini first when GEMINI_API_KEY is set (GEMINI_MODEL optional, then 2.0-flash), else Groq; chat saved in localStorage lse_copilot_chat_v1 with Clear Chat; Listen button per reply) (PR #34 Data Moat: migration 018 ml_outreach_outcomes / ml_deliverability_snapshots / ml_human_feedback, hashes only, analytics/ml_capture.py after the 4 runners, in the 48h backup, docs/DATA_MOAT_SCHEMA.md, /api/ml-export, env ML_HASH_SALT optional) (GitHub numbers differ: PR #19 = GH #15, PR #20 = GH #16). Migrations 001-021 applied, 022 (v_live_senders, system_risk_alerts, rollup cold/warm-up columns) applied 2026-12-04. PR #42 Bug-Risk Shield: tools/bug_risk_guard.py (12 checks) runs in check_pr_rules + ci_gate (with real dashboard build), ops/risk_sentinel.py + Command Center Risk Shield, /api/health/env (HEALTH_CHECK_TOKEN), post_deploy_smoke.yml; recovery_warmup = one tick per run (no self-chaining), primary trigger = apps/cron-dispatcher (Cloudflare, owner deploys) on Neon (009-011 by SQL editor on 2026-12-04; 0 leads APPROVED). The migrate workflow now records files in schema_migrations and runs each once (baselined on live), so it is safe to run (009 by SQL editor; the migrate workflow fails on old dashboard_commands rows, do not rerun it). Vercel deployed PR #14 (commit 224b14e). Branch protection on main requires the `gate` check; admins are not enforced (a direct admin push to main is possible).
- Dashboard: https://send.itcodlab.com (Vercel project lead-sending-engine-dashboard). Owner password login works. GITHUB_REPO and GITHUB_DISPATCH_TOKEN are set in Vercel (Production).
- Mailboxes (2026-12-03): 5 in WARMUP, US, cap 5 (tanu, joni, shobhit, sameer, yashvi @itcodlab.com@gmail.com), added through the dashboard Bulk Add box; sender_1 (faiz2000khan111) is STANDBY. Warm-up round ran once (all 5 at warmup_day 1, 0 auth-paused).
- Mirror sheet "Lead Sending Mirror": configured, last export seen 2026-11-30. The sheet id stays in the SENDING_MIRROR_SHEET_ID secret.
- Safety locks (PR #44 P0, freeze lifted for this PR only, re-lock after merge: Remove hard-deletes a mailbox without history and archives one with history, re-add upserts REMOVED/INCUBATION rows, Actions menu scrolls inside the viewport, guard checks sender_accounts INSERT/SELECT; dexter is WARMUP, simrun still to add): APPROVAL_MODE=true, 0 leads APPROVED (84 NEW), so no cold email can go. Owner set GLOBAL_SEND_ENABLED=true + DRY_RUN=false in Neon on 2026-12-03 for peer warm-up only (recovery_warmup.yml, every 30 min). Stop = dashboard 'Stop all sending'. Spam test (5 mails) found the copy bugs fixed in PR #19.
- Command Center on 2026-12-01: 6 of 8 checks needed attention (guard hash L2, business address, bounce/spam no data, runner heartbeat, sheet sync, Drive access). Cause of the first three: rollup_mirror had no probe settings (fixed by PR #12); the owner still has to set the values.
- Next steps, in order:
  1. Checked 2026-12-03 from rollup_mirror run env: the 4 secrets are set and ENABLE_ROLLUP_MIRROR is true; variable BUSINESS_ADDRESS is still EMPTY (owner must set it). ENABLE_* true (jobs ran): DASHBOARD_COMMANDS, IMAP_WATCHER, WARMUP_RECOVERY, REVERSE_DNC, BACKUP (restore_test failed: no backup found). ENABLE_HEALTH_DIGEST is off. PR #16 adds sync/sender/sticky_hold workflows (variables ENABLE_SYNC, ENABLE_SENDER, ENABLE_STICKY_HOLD not set yet).
  2. Use Records > Add to Suppression for itcodlab.com (DOMAIN) and VIP domains. Built in PR #14: tenant scoped, queued to dashboard_commands, run by ops/suppression_command.py, audited (scope + result only); free-mail domains are rejected twice (form + worker). The free-mail list is copied into src/lib/generated/freemail.ts by bootstrap; edit config/freemail_domains.txt, then run `npm run bootstrap`.
  3. Run Sync + rollup + one DRY_RUN cycle until all 8 checks are green.
- PR #18 (migration 008): Mailboxes > "Change status / cap" (INCUBATION, WARMUP, ACTIVE, STANDBY + cap) queues SET_SENDER; ops/sender_command.py clamps the cap with safety_guard (SD3), skips AUTH_PAUSED / THROTTLE_COOLDOWN, audits old -> new in admin_audit_log. No dashboard switch for DRY_RUN or GLOBAL_SEND_ENABLED on purpose (CLAUDE.md rule 3): the owner changes them in Neon. Backup: overwrites the oldest owner-made `lse-backup-slot-N` file in Backups/ (else creates a file); a Drive 403 now logs its short reason.
- Also: official logo SVG not supplied (BrandLogo.tsx is a stand-in). SD12 (PR #11) sends Pricing Chase +3/+7d and Nurture 30/60/90d as touches 211+ through the normal L1-L9 path; the exact L6 reason is stored in outreach_messages.copy_error_reason (migration 006).
- PR #19 (copy overhaul, no email sent): Email 1 = 50-75 words, 2-4 word subjects per offer key (no "quick question"), no "free", raw audit strings translated (CQ2), 1 signal = 1 offer (IP4), rotating opt-outs without "reply stop" (CQ4), brand now "IT Code Lab". L6 blocks free / quick question / reply stop / guarantee / 100% and raw technical parentheses. sender_1 stays WARMUP; warm-up needs 2+ mailboxes in one geo_pool (1 mailbox = 0 warm-up sends). Message-ID stays our own `<uuid@domain>` (Gmail SMTP keeps it; recovery/X15 rely on it).
- PR #20 (bulk mailboxes, cloud only): Mailboxes > "Bulk Add Mailboxes" box (`email | app_password | display_name | region | cap`, max 25 lines; each line: 16-char password, live SMTP+IMAP(+DNS), cap clamped, Fernet, WARMUP, audited). Same in bulk for 500: manual workflow import_senders.yml + secret BULK_SENDERS_CSV (delete after run; logs show codes only). Brain rules + new-chat prompt: see BRAIN_GUIDE.md. PR #21: warm-up emails use engine/warmup_text.py (20 subjects, personal greeting, no repeat in a round). PR #22 (live placement, migration 009): every 30 min recovery_warmup reads peer warm-up mail in INBOX/Spam over IMAP (engine/placement_probe.py) into seed_placement_logs once per message; engine/health_pause.py moves a WARMUP/ACTIVE mailbox to AUTO_PAUSED (owner-only restart) when spam share of the last 20 checks (min 5) > MAX_SPAM_RATE or 7-day bounce rate (min 20 sends) >= MAX_BOUNCE_RATE, reason in admin_audit_log AUTO_PAUSE. PR #23 (strict graduation, engine/graduation.py): WARMUP -> ACTIVE only with warmup_day >= 14, >= 10 live placement checks spanning >= 14 days and >= 95% PRIMARY in the latest 20; no data = stays WARMUP, no auto-graduate at day 21. PR #24 (migration 010 warmup_reply_queue): recovery_warmup moves peer warm-up mail from Spam to INBOX over IMAP, queues a reply for ~50% of received mails at now+1-4h (sent by a later 30-min run, threaded, 1-2 lines), and waits a random 15-45 s between mailbox logins (budget 420 s, workflow timeout 20 min). No sleeps of hours. PR #25 (migration 011, engine/double_lock.py): cold email leaves only if GLOBAL_SEND_ENABLED=true AND DRY_RUN=false (read live before each SMTP), first-touch lead is APPROVED, mailbox is ACTIVE AND verified_placement_pass (>= 10 live checks, >= 95% PRIMARY in latest 20; refreshed every warm-up run). PR #26 (migration 012 ops_events, seed_placement_logs.rescued): home = KPI strip + 7d/30d trend + angle leaderboard + live ops feed (GitHub last run, next cron, numeric events); /fleet = per-mailbox 0-100 health score and tier, stage/scheduler, graduation meter, telemetry drawer.
