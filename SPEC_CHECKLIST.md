# SPEC_CHECKLIST.md - build tracker

Tick a box only when the item is merged and tested. PR #1-#5 are built; PR #6 is open.

## PR ladder
- [x] PR #1 Foundation: memory files, CI gate, 18-table schema, vault, logger, DB helpers
- [x] PR #2 Sync bridge + reverse-DNC + immutable safety guard + multi-country/DPDP compliance
- [x] (folded into PR #2) Google Sheet sync, checkpoints, dead letter, dedupe (MA2 in code)
- [x] PR #3 Copy engine + clean MIME + walking-skeleton Gmail sender + warm-up + Drive/re-verify adapters + smoke test
- [x] PR #4 4-step IMAP reply watcher + approval loop + recovery + Copy_Brain + rollups + Sending Mirror + backups
- [x] PR #5 Dashboard UI and ops views (apps/dashboard, 6 screens)
- [ ] PR #6 reserved (XOAUTH2 Wave 2, billing credits)

## Rule codes locked in PR #1
- [x] AM1 CLAUDE.md rules file (< 60 lines)
- [x] AM2 STATE.md live status (< 80 lines), auto-shown by .claude/settings.json
- [x] AM3 ARCHITECTURE.md full map
- [x] AM4 CHANGELOG.md append-only history, enforced by tools/check_pr_rules.py
- [x] T01 leads
- [x] T02 sender_accounts
- [x] T03 outreach_messages
- [x] T04 approval_queue
- [x] T05 copy_brain_stats
- [x] T06 suppression_list
- [x] T07 sync_checkpoints
- [x] T08 sync_dead_letter
- [x] T09 company_locks
- [x] T10 mx_domain_cache
- [x] T11 system_config (safe defaults seeded)
- [x] T12 seed_placement_logs (SD14)
- [x] T13 dashboard_daily_rollups (SD17)
- [x] T14 organizations
- [x] T15 users
- [x] T16 subscriptions
- [x] T17 tool_runs
- [x] admin_audit_log (DS2), append-only, the 18th table
- [x] G5 credentials stored only Fernet-encrypted
- [x] X10 plaintext credential writes rejected (vault + CHECK constraint)
- [x] MA2 one lead per human: UNIQUE (tenant_id, email_lower) + partial UNIQUE (tenant_id, person_fingerprint)
- [x] SD16 suppression tiers GLOBAL / TENANT_SCOPED
- [x] A5 Row-Level Security on every tenant table
- [x] R2 connect_timeout 10s, statement_timeout 15000ms
- [x] R3 Neon cold-start retry 2s, 5s, 10s
- [x] B4 (PR #2 definition) GitHub Secret Scanning + Push Protection on; .gitignore + CI block tracked .env/key files; Bitwarden offline backup of FERNET_MASTER_KEY and Gmail 2FA codes. Code part is done; the GitHub setting and Bitwarden backup are owner actions (see STATE.md)

## Codes referenced by the schema, built in later PRs
- [x] SD2 action_uuid idempotency + optimistic lock in approve_and_send (PR #4)
- [x] SD13 30-minute SLA + one escalation per overdue approval (PR #4)
- [x] N1 email_sha256 population on suppression + 1-command erasure (PR #2)
- [x] MA3 counted_utc_date on every send + 6 h cooldown on 421/454 (PR #3)

## PR #2 codes (all built and tested)
Safety core (safety/, PROTECTED)
- [x] L2, IP1, MA8 safety_guard.py: hard ceilings, SD3 clamp, read-only module, SHA-256 integrity check
- [x] SD3 clamp_daily_limit (free Gmail 15 cold/30 total, custom domain 50)
- [x] M1-M5, Z1, B1-B2, N1, MA4 country_rules.py + send_window.py: US/IN/UK allowlist, blocked TLD/phone/area codes, ISO-2 normalizer, US timezone routing, DST, holidays, UK PECR, India DPDP strict
- [x] L4, X5, B3, A10, SD16 suppression.py: GLOBAL vs TENANT_SCOPED, EMAIL vs DOMAIN, free-mail never domain-suppressed, SEG detector
- [x] L5, X4 company_lock.py: atomic 7-10 day lock
- [x] B7, Z3, SD7 kill_switch.py: fast flag read, auto-halt thresholds, off-only
- [x] L1, X6 preflight.py: SPF/DKIM/DMARC, Spamhaus DBL, 3-resource Drive check
- [x] N1 db/erase_lead.py: DPDP/GDPR erasure, hash kept
Sync (sync/)
- [x] S1, S2, S3, S4 header-name mapping, dead letter, 500-row cursor with self-healing, state preservation
- [x] S6 advisory lock (xact-level, see ARCHITECTURE.md), S7 manual CSV fallback
- [x] X1, X2, X3, X7, X8, E2, MA2 checkpoints, 30-day MX cache, stale flag, Claim-All-Then-Close, tiers, Other_Extra_Info, dual dedup
- [x] X19 reverify.py: just-in-time re-verify, 90-day expiry and cooldown
- [x] S5, E4 reverse_dnc.py + export_dnc_to_sheet.py: daily append-only flush, 15K-row rotation

## PR #3 codes (all built and tested)
Adapters
- [x] R2 adapters/google_drive.py (Sheets + Drive editor check, 15 s), adapters/reverify_client.py (X19, 15 s, local MX fallback)
Copy engine (copy_engine/, folder renamed from copy/ because it shadows Python's stdlib `copy`)
- [x] CQ1, CQ2, MA5 sanitizer.py: titles, ALL CAPS, non-human names, stray { } | removal, flags to plain English
- [x] CQ4-CQ9, IP4, C4, Q1, F1 templates.py, followups.py, offers.py, footers.py, schedule.py, spintax.py: 5-part formula, soft CTA, tone pools, one signal = one offer, nested spintax, 10 footers, 2-line address, verified-only proof (config/case_studies.json), hybrid SHEET_CLAUDE / AUTO_ENGINE, 3 touches + P1 4th, bare domain in Email 2 only
- [x] L6, CQ3, IP3, MA5 render_guard.py + composer.py: strict 3 stages, guard last, 60 spam words, 40-85 words, COPY_ERROR routing
- [x] IP2, E5 mime_builder.py: pure text/plain, domain-aligned Message-ID, no X-Mailer / List-Unsubscribe, enforced Re: + In-Reply-To + References
Senders and engine
- [x] G1-G4, E1 senders/auth_adapter.py + sender_state.py: SMTP 587 / IMAP 993, outlook refused, 535/534 AUTH_PAUSED + ntfy, 421/454 six-hour cooldown
- [x] L7, L8, R1-R3, E5, MA3, SD7, OS4 engine/sender.py + outbox, selector, gates, prepare, dispatch, session: write-ahead lock, kill-switch before every send, 3-8 min gap, 25 min budget, 20 s socket, DRY_RUN / APPROVAL_MODE, P1 ordering, PRE_SEND_HOOK
- [x] L9, X14, M5, SD14 engine/warmup.py, incubation.py, seed_test.py: 14-21 day peer warm-up, HMAC X-Warmup-Token, always-on 1:1, country-scoped auto-incubation, seed placement log
- [x] R5, B8 ops/ntfy_client.py, ops/health_digest.py (+ health_digest.yml, off until ENABLE_HEALTH_DIGEST)
- [x] OS4 smoke_test/run_smoke.py: Sync -> Safety -> Copy -> Write-ahead send -> Kill-switch halt -> Warm-up

## PR #4 codes (all built and tested)
Inbox (inbox/)
- [x] OS1, MA6 reply_text.py + mime_decode.py: visible_reply (intent only) vs full_body (referral / thread only); quoted CAN-SPAM footer cannot cause an opt-out
- [x] OS2 mime_decode.py + dsn_parser.py: email.policy.default, quoted-printable / base64 / odd charsets, DSN parsing
- [x] R4 imap_fetch.py + collect.py: UID > last_seen_uid, header peek first, 20 KB body cap, per-folder watermarks (UIDVALIDITY aware)
- [x] OS3 collect.py: [Gmail]/All Mail watermark check + daily [Gmail]/Spam for contacted senders only; inbox_seen dedupes
- [x] X17, OS2 bounce_handler.py: step 1 first; 5.x.x hard -> BOUNCED + GLOBAL suppression; 4.x.x soft -> 4 h / 24 h / 72 h then SOFT_BOUNCE_EXHAUSTED
- [x] X14 filters.is_self (step 2); X13, C6 filters.is_auto / is_ooo + ooo.py (step 3, return date + 1 business day, else +7 d)
- [x] SD21 filters.is_promo (step 3.5, silent drop); X16, SD11, SD21, MA6 matcher.py + pipeline.py (step 4: 3-key thread match, 45-day referral -> REFERRAL_HOT, else UNTRACKED)
- [x] B2, SD13, SD16, SD2 approval_loop.py + drafts.py: auto-stop follow-ups, TENANT_SCOPED opt-out, 30 min SLA, action_uuid, Gmail Draft with 2 EST/IST slots, priority-5 zero-PII push
- [x] SD2, X22 approve_send.py: optimistic claim, Sent-folder double-reply check, kill-switch + suppression, never twice
Engine, analytics, ops, db
- [x] X15, MA3 engine/recovery.py: SENDING_LOCKED > 45 min settled via the Sent folder, no double counting
- [x] X11 engine/sticky_hold.py: 5-day hold -> 30-day SENDER_ABORTED_COOLDOWN -> fresh Email 1
- [x] B6, C7 analytics/copy_brain.py: rank by positive reply rate (min 30 sends), retire above 3% opt-out, 70/20/10 picker, pipeline_usd per angle and industry
- [x] SD17, SD18 analytics/traffic.py + health_metrics.py + ops/rollup_and_mirror.py: one atomic upsert per day
- [x] SD20 ops/sheet_mirror.py: 4 zero-PII tabs in ONE values_batch_update call; OS4 ops/event_bus.py
- [x] X20 db/backup.py + adapters/drive_files.py: weekly encrypted Drive backup, 90-day body archival after upload, 750 MB alert
- [x] B8 db/restore_test.py: monthly integrity check of the newest backup
- [x] Workflows (all off by default): imap_watcher.yml, rollup_mirror.yml, backup.yml

## PR #5 (dashboard + backend wires)
- [x] B6, IP4 copy_engine: Copy_Brain 70/20/10 picker inside the composer, limited to angles that fit the signal
- [x] X15, L9 ops/recovery_warmup.py + recovery_warmup.yml (off until ENABLE_WARMUP_RECOVERY)
- [x] DS2, SD2 db/migrations/005_dashboard.sql + ops/dashboard_commands.py + dashboard_commands.yml: queued actions
- [x] MA8, M1, X6 ops/health_probes.py: guard hash, compliance, Drive flags for the 8-check bar
- [x] DS2, OS4 apps/dashboard auth: Cloudflare Access JWT, dev bypass off in production, First-Login Admin Lock, CSRF
- [x] DS2 every action writes admin_audit_log (zero PII) in the same transaction; SD5, A5 RLS tenant transaction
- [x] SD1, SD6, MA7 no polling: load on open + Refresh button; SD17 charts from dashboard_daily_rollups
- [x] OS4 GET /api/mcp read-only zero-PII KPIs; SD4 GET /api/senders never returns credentials
- [x] DS1, SD7-SD9, SD18, SD19 Screen 1: Command Center, 8 checks, kill-switch (OFF only), speed, country split, Sync Now
- [x] SD2, SD11-SD13, SD15, SD21, X22 Screen 2: 4 views, SLA badge, bulk actions, timeline drawer, Approve & Send, DNC, Forget
- [x] SD3, SD4, SD14, DS3 Screen 3: fleet, 14-day placement, DNS, Add New Sender (login + DNS first, then Fernet), lower-only limit
- [x] B6, C7, CQ9, L6 Screen 4: Copy_Brain leaderboard, COPY_ERROR queue, verified proof
- [x] C2, C4, C7 Screen 5: Kanban + table, deal value $/rupee, LinkedIn note task, source + angle
- [x] SD16, SD20, DS2 Screen 6: suppression search, mirror status, audit log viewer
