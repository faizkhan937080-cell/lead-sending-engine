# Data Moat schema (ML warehouse, schema_version 1)

Purpose: a proprietary, anonymized dataset of outreach outcomes, deliverability and human feedback. Built for model training and M&A due diligence.

## Tables (migration 018, all tenant RLS, all in the 48h backup)
| Table | One row is | Idempotency key |
|---|---|---|
| `ml_outreach_outcomes` | one send, bounce or reply event | `(tenant_id, event_key)`: `m<id>:SENT`, `m<id>:BOUNCED`, `a<id>` |
| `ml_deliverability_snapshots` | one mailbox per UTC day | `(tenant_id, snapshot_key)`: `s<id>:<date>` |
| `ml_human_feedback` | one human decision | none (append only) |

## Lineage and provenance
- Source of truth: `outreach_messages`, `approval_queue`, `seed_placement_logs`, `sender_accounts`, `leads`.
- Python: `analytics/ml_capture.py` runs after `recovery_warmup`, `sender_run`, `imap_watcher` and `rollup_and_mirror`. It copies derived facts only.
- Dashboard: `lib/ml-feedback.ts` writes `ml_human_feedback` from `/inbox` replies (template and edited flag), `/copy` saves and Copilot thumbs.
- Every row carries `schema_version` and `recorded_at`. A schema change adds a new version number; old rows are never rewritten.

## PII isolation
- Lead and mailbox ids become `entity_hash` and `sender_hash`: first 32 hex of HMAC-SHA256 with a secret salt (`ML_HASH_SALT`, else derived from `FERNET_MASTER_KEY`). The salt is never stored. Hashes cannot be joined back without the salt and the source database.
- No email, name, company, domain, subject, body or URL is ever copied. Word count and hour/day buckets replace the text.
- `metadata_json` passes `scrubMeta`: short tokens, numbers and booleans only; keys that look like mail, pass, token, secret, url, body, name or phone are dropped.
- Command Center runs a live PII-free check (no `@` in metadata, every hash is 32 hex) and shows the badge.
- The JSONL export (`/api/ml-export`) selects explicit columns only, and no `tenant_id`, row id or free text.

## Failure isolation
`safe_sweep` and `recordFeedback` swallow every error and log only the exception class. A failed ML write never fails sending, warm-up, the mirror or a dashboard action.

## Erasure
Deleting a lead removes its source rows; ML rows hold only an irreversible hash, so no personal data remains in the warehouse.
