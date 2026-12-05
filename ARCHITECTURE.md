# ARCHITECTURE.md - lead-sending-engine

Multi-tenant outbound engine on Neon PostgreSQL. Default tenant: `agency_self`.
Design rules: 1 file = 1 job, every Python file < 150 lines, zero PII in logs, secrets only
in env/GitHub Secrets, credentials only through the Fernet vault.

## 1. Folder map (PR #1 state; "later" = planned, not built)

```
lead-sending-engine/
  CLAUDE.md               rules (AM1)
  STATE.md                live status (AM2), auto-shown at session start
  ARCHITECTURE.md         this map (AM3)
  CHANGELOG.md            append-only history (AM4)
  SPEC_CHECKLIST.md       PR ladder + locked rule codes tracker
  README.md               3-line pointer
  requirements.txt        exact pins (==)
  pytest.ini              testpaths=tests, pythonpath=.
  .env.example            variable names only, no values
  .gitignore              blocks .env, *.json, *.csv, data/, *.key, *.pem, caches, venvs
  .claude/settings.json   SessionStart hook: prints STATE.md
  .github/workflows/ci_gate.yml   job `gate`: rules check -> install -> pytest (+ Postgres service)
  tools/check_pr_rules.py PR rule gate, stdlib only, PROTECTED
  core/logger.py          zero-PII structured logger + [FAIL] diagnostics
  db/connection.py        pooled Neon connection, R2 timeouts, R3 retry, tenant context
  db/vault.py             Fernet encrypt/decrypt, plaintext rejection
  db/migrate.py           idempotent migration runner
  db/migrations/001_init_schema.sql   18 tables, indexes, RLS, seeds, audit trigger
  tests/                  vault, logger, schema SQL, connection, PR rules, hygiene, live migrate
  safety/                 later (PR #2): safety_guard.py, PROTECTED
  sync/ sending/ replies/ dashboard/   later (PR #3-#6)
```

## 2. Neon schema overview (18 tables, all in 001_init_schema.sql)

T-codes follow the order of the PR #1 brief; admin_audit_log (DS2) is the 18th table.
"RLS" = Row-Level Security policy `tenant_isolation` on `tenant_id = current_setting('app.current_tenant_id', true)`.

| Code | Table | Job | Key constraints |
|---|---|---|---|
| T01 | leads | one row per human prospect | UNIQUE (tenant_id, email_lower); MA2 partial UNIQUE (tenant_id, person_fingerprint) where not null; RLS |
| T02 | sender_accounts | mailboxes that send | email UNIQUE; auth_type APP_PASSWORD/XOAUTH2; geo_pool US/IN/UK; 6 statuses; credentials CHECK 'gAAAAA%' (G5/X10); RLS |
| T03 | outreach_messages | each touch sent | status SENDING_LOCKED/SENT/BOUNCED/COPY_ERROR; UNIQUE (tenant_id, lead_id, touch_number); counted_utc_date (MA3); RLS |
| T04 | approval_queue | replies awaiting human approval | intent_class 6 values; action_uuid UNIQUE (SD2); sla_due_at_utc (SD13); RLS |
| T05 | copy_brain_stats | per-angle performance counters | UNIQUE key across angle/region/industry/department/signal; RLS |
| T06 | suppression_list | do-not-contact | SD16 tiers GLOBAL (tenant_id NULL) / TENANT_SCOPED (tenant_id required); scope EMAIL/DOMAIN; email_sha256 (N1); RLS + global_read |
| T07 | sync_checkpoints | sheet sync position | PK (sheet_id, tab_name); global, no tenant |
| T08 | sync_dead_letter | rows that failed sync | raw_payload_json JSONB; global |
| T09 | company_locks | one active contact per company | PK (tenant_id, company_domain); RLS |
| T10 | mx_domain_cache | MX provider / SEG lookups | PK domain; global |
| T11 | system_config | kill-switch settings | PK key; seeded safe defaults; global |
| T12 | seed_placement_logs | inbox placement tests (SD14) | placement PRIMARY/PROMOTIONS/SPAM; RLS via owning sender |
| T13 | dashboard_daily_rollups | daily metrics (SD17) | PK (rollup_date_utc, tenant_id); RLS |
| T14 | organizations | tenants | PK tenant_id; RLS |
| T15 | users | people with access | email UNIQUE; role SUPER_ADMIN/SUBSCRIBER/COMMUNITY_FREE; RLS |
| T16 | subscriptions | billing state | RLS |
| T17 | tool_runs | credit usage | RLS |
| DS2 | admin_audit_log | who did what | append-only trigger blocks UPDATE/DELETE; RLS |

Seeds (system_config): GLOBAL_SEND_ENABLED=false, DRY_RUN=true, APPROVAL_MODE=true,
REPLY_MODE=APPROVAL, INDIA_DPDP_STRICT_MODE=false (ON CONFLICT DO NOTHING, so owner edits survive reruns).

RLS notes (A5): 14 tables have RLS enabled and FORCED. Four are global infra tables without
tenant_id (T07, T08, T10, T11). Roles with BYPASSRLS (including Neon's default owner role)
skip RLS, so the app must connect with a role that lacks BYPASSRLS. Every transaction calls
`set_tenant_context(conn, tenant_id)`, which uses transaction-local `set_config` because the
Neon pooler is PgBouncer in transaction mode.

## 3. Runtime helpers

- core/logger.py: `mask()` hides emails, URL credentials, bearer tokens, key=value secrets and
  long token-like strings. `Logger.info/warning/error` write JSON lines; fields named like
  secrets print `***`. `fail(module, error, line)` prints one line: `[FAIL] module | error | line`.
- db/connection.py: `build_dsn()` requires a `-pooler` host, forces `sslmode=require`,
  sets `connect_timeout=10` (R2). `connect()` retries after 2s, 5s, 10s (R3). `apply_timeouts()`
  sets `statement_timeout=15000` per transaction (R2). `DB_ALLOW_DIRECT=1` relaxes pooler/SSL
  for local or CI Postgres only.
- db/vault.py: Fernet (AES-128-CBC + HMAC-SHA256) keyed by `FERNET_MASTER_KEY`. Missing or bad
  key, wrong key and plaintext writes raise `VaultError` with no secret in the message.
- db/migrate.py: runs `db/migrations/*.sql` in name order; each file in one transaction under an
  advisory lock; migrations must be idempotent.

## 4. CI gate (job `gate`, .github/workflows/ci_gate.yml)

1. `tools/check_pr_rules.py <base>`: code/workflow/config change needs STATE.md changed and a
   new CHANGELOG.md entry; CHANGELOG.md must keep its old text unchanged (append-only);
   protected files (safety/, tools/check_pr_rules.py, .github/workflows/ci_gate.yml) need a new
   standalone `APPROVED-BY-FAIZ: YYYY-MM-DD <reason>` line; tracked secrets, .env, keys, csv,
   json (except .claude/settings.json) and data/ fail the scan.
2. `pip install -r requirements.txt` (pinned).
3. `python -m pytest` must pass 100%. A Postgres 16 service container enables the live migration test.
Bootstrap: if the base branch has no CHANGELOG.md yet, step 1 skips the diff rules once.

## 5. Six-PR build ladder

1. PR #1 Foundation (this PR): everything above.
2. PR #2 Safety core: safety/safety_guard.py (the only gate any send must pass), reads
   system_config kill-switches, checks suppression (SD16, email + domain + hash N1), enforces
   sender daily limits and UTC day counting, tenant context helpers for services.
3. PR #3 Lead intake: Google Sheet sync with sync_checkpoints and sync_dead_letter, row hashing,
   lead upsert with MA2 person fingerprint dedupe, company_locks, mx_domain_cache lookups.
4. PR #4 Sending engine: SMTP app-password and XOAUTH2 senders decrypted via the vault, warmup
   schedule, sticky sender, send windows, outreach_messages locking (SENDING_LOCKED then SENT),
   soft-bounce retry, copy angle selection.
5. PR #5 Reply handling: IMAP intake per sender (last_seen_uid), intent classification, approval_queue
   with idempotent actions (SD2) and SLA (SD13), Gmail drafts, OOO and referral handling.
6. PR #6 Dashboard and ops: daily rollups (SD17), placement test logging (SD14), copy_brain_stats
   feedback loop, admin audit writes (DS2), organizations/users/subscriptions/credits (tool_runs).
Scope of PR #2-#6 can be adjusted by the owner; update this section and SPEC_CHECKLIST.md when it changes.

## 6. PR #2 additions (safety + sync)

New files (all < 150 lines, one job each):
```
config/freemail_domains.txt    50 free-mail domains (UK PECR, domain-suppression guard)
db/migrations/002_sync_safety.sql   uq_suppression_sha, ix_leads_stale, ix_leads_next_send
db/erase_lead.py               N1 erasure CLI + function
safety/ (PROTECTED)
  safety_guard.py   ceilings, SD3 clamp, read-only module, SHA-256 integrity (MA8)
  freemail.py       free-mail list loader (shared)
  country_rules.py  allowlist US/IN/UK, blocked TLD/phone/area, normalizer, PECR, DPDP
  send_window.py    US timezone routing, 11:30-13:30 ET overlap, DST, holidays
  suppression.py    GLOBAL/TENANT_SCOPED, EMAIL/DOMAIN, SEG detector
  company_lock.py   atomic 7-10 day company lock
  kill_switch.py    is_global_send_enabled, Z3 auto-halt (off only)
  preflight.py      SPF/DKIM/DMARC, Spamhaus DBL, Drive editor check
sync/
  statuses.py       status names + protected set
  sheet_mapping.py  header-name mapping, Other_Extra_Info, tiers, fingerprint
  checkpoint.py     500-row cursor, row hash, self-healing
  lead_upsert.py    dual-key dedup (email + person fingerprint), S3 protection
  mx_lookup.py      DNS MX + 30-day cache table
  batch_writer.py   per-row savepoint, dead letter, country/suppression status
  sync_bridge.py    Claim-All-Then-Close loop, advisory lock, checkpoint compare-and-swap
  csv_import.py     S7 manual fallback
  sheet_client.py   gspread adapter (RAW writes)
  reverify.py       X19 just-in-time re-verify, expiry, cooldown
  reverse_dnc.py    S5 daily append-only flush; export_dnc_to_sheet.py = 15K-row rotation
.github/workflows/reverse_dnc.yml   cron 00:00 UTC (05:30 IST), off until ENABLE_REVERSE_DNC
tests/                          helpers.py (FakeSheet, FakeResolver, Tracker) + 16 new suites
```

Data flow: Sheet tab -> sheet_client -> sheet_mapping (by header name) -> batch_writer
(suppression, country, PECR, DPDP, stale) -> lead_upsert (MA2 dual dedup, S3 protected statuses)
-> leads. Bad rows -> sync_dead_letter with a reason that holds no row data.

Claim-All-Then-Close (X7): sync_bridge never keeps a DB session open while talking to Google or
DNS. Session 1 reads the checkpoint; the Sheet read and MX lookups run with no connection;
session 2 is one transaction: advisory lock, checkpoint compare-and-swap, upserts, checkpoint advance.

Deviation S6: `pg_try_advisory_xact_lock` (transaction level) replaces a session lock, because
Neon's PgBouncer (transaction mode) can hand a different backend to the next statement.

Immutability (MA8): safety_guard.py swaps its module class so assignments raise; boot code calls
`require_guard_integrity()` which compares the file's SHA-256 to EXPECTED_SAFETY_GUARD_SHA256.
Kill-switch rule: code may only write GLOBAL_SEND_ENABLED='false'.

Erasure (N1): erase_lead deletes the lead, messages, approval items and matching dead-letter rows
in one transaction and leaves only SHA-256 rows in suppression_list.

## 7. PR #3 additions (copy, sender, warm-up)

Ladder note: PR #3 now holds copy + sender + warm-up; the IMAP reply watcher is PR #4 and the
dashboard UI is PR #5 (SPEC_CHECKLIST.md has the current ladder; section 5 above is the old plan).

```
adapters/google_drive.py     make_sheet_client() + DriveAdapter.can_edit() (15 s timeouts)
adapters/reverify_client.py  HttpVerifier (Bearer key, https only) + local MX fallback
copy_engine/                 (folder is not named copy/: that would shadow Python's stdlib)
  sanitizer.py   stage 1: titles, caps, non-human names, strip { } |, flags -> English
  spintax.py     stage 2: nested {a|b}, then %variables%
  templates.py   Email 1 formula + US_UK / INDIA tone pools + subjects
  followups.py   touches 2-4 (bare domain itcodlab.com only in touch 2)
  offers.py      IP4 one signal = one offer, verified proof or free-audit line
  footers.py     10 opt-out lines + 2-line address; schedule.py  Day 0/+3/+7-8/+12-14 (P1 only)
  render_guard.py stage 3 (L6) ; composer.py runs 1 -> 2 -> 3 ; mime_builder.py pure text/plain
senders/auth_adapter.py      SMTP 587 / IMAP 993 profiles, outlook refused, error classes
senders/sender_state.py      credentials via vault, UTC day counter, AUTH_PAUSED, 6 h cooldown
engine/sender.py             run loop; selector.py (who), gates.py (safety), prepare.py (copy+MIME),
                             outbox.py (write-ahead rows), dispatch.py (SMTP + result), session.py
engine/warmup.py incubation.py seed_test.py   L9, X14, M5, SD14
ops/ntfy_client.py health_digest.py           R5, B8 ; smoke_test/run_smoke.py + fakes.py
db/migrations/003_warmup.sql                  sender_accounts.last_warmup_utc_date
```

Send path per email: select (P1 first) -> gates (suppression, window, SEG, company lock) -> compose
(3 stages) -> MIME -> gap -> [kill-switch read + SENDING_LOCKED row + counter] -> SMTP -> SENT.
No DB session is open during SMTP or sleep. Login refused (534/535) pauses the sender with no retry;
421/454 cools it for 6 hours; both delete the unsent lock row. A timeout after DATA keeps the row
locked so the touch is never sent twice. Follow-ups use the same mailbox and thread by header.

Lead statuses added: APPROVED (owner OK for a first email), CONTACTED (sequence running); a finished
sequence ends in EXHAUSTED_COOLDOWN, which reverify.py releases after 90 days.

## 8. PR #4 additions (replies, recovery, analytics, mirror, backups)

```
inbox/reply_text.py      visible_reply (typed text only)      mime_decode.py  Inbound(visible_reply, full_body)
inbox/dsn_parser.py      bounce / DSN reader                  filters.py      self, auto, OOO, promo yes/no
inbox/ooo.py             OOO return date + 1 business day     classifier.py   POSITIVE / QUESTION / OPT_OUT / UNCERTAIN
inbox/matcher.py         3-key thread match + referral match  bounce_handler.py  step 1 database actions
inbox/pipeline.py        the 4 steps in order                 approval_loop.py  queue, stop, opt-out, SLA
inbox/drafts.py          draft text + Gmail Draft APPEND      approve_send.py   approve_and_send
inbox/imap_fetch.py      one mailbox over IMAP (read only)    collect.py        INBOX / All Mail / Spam reader
inbox/imap_watcher.py    one cycle per mailbox
engine/recovery.py       stuck SENDING_LOCKED rows (X15)      engine/sticky_hold.py  dead sticky sender (X11)
analytics/copy_brain.py  angle ranking + picker               traffic.py, health_metrics.py  rollup numbers
ops/rollup_and_mirror.py rollup + export   sheet_mirror.py    4 tabs, 1 call    event_bus.py  in-process events
db/backup.py restore_test.py adapters/drive_files.py          encrypted backup, check, Drive file I/O
db/migrations/004_inbox.sql  folder_uids, last_spam_check_utc_date, hold_started_utc, escalated_at_utc,
                             SOFT_BOUNCE_* outreach statuses, table inbox_seen (the 19th table, RLS on)
```

Watch cycle per mailbox (no DB session is open during IMAP, SMTP or HTTP):
read watermarks -> IMAP read (headers first, body <= 20 KB, own / warm-up / bulk skipped before download)
-> ONE DB session: per message `inbox_seen` insert (once only) -> pipeline -> watermarks saved ->
drafts appended and ntfy pushes sent after the session closed.

Pipeline order: [1] DSN (hard = BOUNCED + GLOBAL suppression, soft = 4 h / 24 h / 72 h retries of the SAME
touch, then SOFT_BOUNCE_EXHAUSTED) -> [2] own warm-up mail / own mailboxes -> [3] auto-responders; OOO moves
the follow-up -> [3.5] unmatched promo / newsletter dropped -> [4] thread keys (Message-ID, From, subject +
domain); else a 45-day cross-domain referral scan of full_body = REFERRAL_HOT; else UNTRACKED (silent).
Intent uses visible_reply only; referral and thread matching use full_body only.

Lead statuses added: REPLIED, UNSUBSCRIBED, PAUSED_REFERRAL, SOFT_BOUNCE_EXHAUSTED, PAUSED_SENDER_HOLD,
SENDER_ABORTED_COOLDOWN (all protected from Sheet re-sync). Old threads archived by touch_number + 100.
approval_queue.status: PENDING, SENDING, SENT, SKIPPED_*, INFO (OOO), UNTRACKED.

## 9. PR #5 additions (dashboard, command queue, wires)

```
apps/dashboard/                      Next.js App Router + Tailwind + pg (send.itcodlab.com behind Cloudflare Access)
  manifest.mjs, scripts/bootstrap.mjs  source of package.json + tsconfig.json (the gate refuses tracked *.json)
  src/app/                           6 screens: / inbox fleet copy crm records;  api/mcp, api/senders
  src/actions/                       server actions (thin): system, inbox, fleet, crm
  src/lib/auth/                      cf-jwt (Access JWT), admin-lock (first login), csrf, actor, current
  src/lib/db/                        pool (-pooler URL), tx (BEGIN + set_config tenant), audit (zero-PII row)
  src/lib/services/                  the rules: inbox, inbox-people, senders, add-sender-flow, crm, commands, killswitch
  src/lib/queries/                   read-only, LIMIT 50 cursor pages: overview, inbox, fleet, copy, crm, records
  src/lib/mail/                      live-login (SMTP 587 / IMAP 993), dns-check (SPF/DKIM/DMARC/Spamhaus), dns-cache
  src/lib/crypto/fernet.ts           encrypt only; tokens are read by db/vault.py
ops/dashboard_commands.py + command_handlers.py   runs rows of dashboard_commands (APPROVE_SEND, REVERSE_DNC, SYNC_NOW, ERASE_LEAD)
ops/recovery_warmup.py               recovery.reconcile, then warm_round only while sending is on and DRY_RUN is off
ops/tick_lease.py                    PR #45 lease row in system_config (take/release in short transactions); replaces the session advisory lock that broke on the Neon pooler
ops/health_probes.py                 guard_ok, compliance_ok, drive_ok written into the rollup (diagnostics bar)
db/migrations/005_dashboard.sql      approval_queue read/tag/archive/snooze, leads deal + subsequence columns,
                                     table dashboard_commands (the 20th table, RLS on), cursor indexes
```

Request path: Cloudflare Access -> `Cf-Access-Jwt-Assertion` verified on the server (signature, issuer, audience)
-> users row (first login claims SUPER_ADMIN, strangers get 403) -> workspace cookie (SameSite=Strict, SUPER_ADMIN
only) -> ONE transaction: `set_config('app.current_tenant_id', ..., true)`, the change, its `admin_audit_log` row.
The browser never holds a database URL and never runs SQL. No timers, no sockets: pages read on open + Refresh.

Actions that need SMTP, IMAP, Google or erasure are queued (`dashboard_commands.action_uuid` is UNIQUE, so a double
click is one command), the worker is woken with workflow_dispatch (optional token) and also runs every 15 minutes.
Approve & Send keeps the engine's own lock (UPDATE ... WHERE action_uuid AND status='PENDING' AND latest_msg_id)
and the X22 Sent-folder check. The dashboard can only turn GLOBAL_SEND_ENABLED off (rule 3) and can only lower a
sender's limit; the ceilings in src/lib/limits.ts are compared with safety_guard.py by tests/test_dashboard_rules.py.
