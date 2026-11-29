-- 004_inbox.sql | PR #4 | Idempotent. Additive only: never edits 001-003.

-- R4/OS3: one UID watermark per mailbox folder, e.g. {"INBOX": {"uid": 120, "v": 1}}.
ALTER TABLE sender_accounts ADD COLUMN IF NOT EXISTS folder_uids JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE sender_accounts ADD COLUMN IF NOT EXISTS last_spam_check_utc_date DATE;

-- X11: when a follow-up was put on hold because its sticky sender is down.
ALTER TABLE leads ADD COLUMN IF NOT EXISTS hold_started_utc TIMESTAMPTZ;

-- SD13: set once when an approval item is past its 30-minute SLA and the owner was re-alerted.
ALTER TABLE approval_queue ADD COLUMN IF NOT EXISTS escalated_at_utc TIMESTAMPTZ;

-- OS2: soft bounces wait for a retry; after the last strike the touch is exhausted.
ALTER TABLE outreach_messages DROP CONSTRAINT IF EXISTS outreach_messages_status_check;
ALTER TABLE outreach_messages ADD CONSTRAINT outreach_messages_status_check CHECK (status IN
  ('SENDING_LOCKED', 'SENT', 'BOUNCED', 'COPY_ERROR', 'SOFT_BOUNCE_RETRY', 'SOFT_BOUNCE_EXHAUSTED'));

-- Every inbound message is processed once. msg_key = sha256 of the Message-ID (no address kept).
CREATE TABLE IF NOT EXISTS inbox_seen (
  sender_id BIGINT NOT NULL REFERENCES sender_accounts(id) ON DELETE CASCADE,
  tenant_id TEXT NOT NULL DEFAULT 'agency_self',
  msg_key TEXT NOT NULL,
  outcome TEXT NOT NULL,
  seen_at_utc TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (sender_id, msg_key)
);
CREATE INDEX IF NOT EXISTS ix_inbox_seen_time ON inbox_seen (seen_at_utc);

ALTER TABLE inbox_seen ENABLE ROW LEVEL SECURITY;
ALTER TABLE inbox_seen FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON inbox_seen;
CREATE POLICY tenant_isolation ON inbox_seen
  USING (tenant_id = current_setting('app.current_tenant_id', true))
  WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true));
