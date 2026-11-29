-- 002_sync_safety.sql | PR #2 | Idempotent. Additive only: never edits 001.

-- N1: an erased person stays suppressed by hash only (no email kept). One hash per tenant.
CREATE UNIQUE INDEX IF NOT EXISTS uq_suppression_sha ON suppression_list
  ((COALESCE(tenant_id, '')), email_sha256)
  WHERE scope = 'EMAIL' AND email_sha256 IS NOT NULL;

-- X3/X19: find stale leads fast.
CREATE INDEX IF NOT EXISTS ix_leads_stale ON leads (tenant_id, status, verified_at);
-- X19: next-day batch selection.
CREATE INDEX IF NOT EXISTS ix_leads_next_send ON leads (tenant_id, next_send_at_utc);
