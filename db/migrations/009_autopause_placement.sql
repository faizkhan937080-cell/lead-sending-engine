-- PR #22: AUTO_PAUSED status (spam/bounce breach) + de-duplication key for live placement checks.
-- Idempotent: the CHECK is dropped by its default name and re-added with the new value.
ALTER TABLE sender_accounts DROP CONSTRAINT IF EXISTS sender_accounts_status_check;
ALTER TABLE sender_accounts ADD CONSTRAINT sender_accounts_status_check CHECK (status IN
  ('ACTIVE', 'WARMUP', 'STANDBY', 'INCUBATION', 'AUTH_PAUSED', 'THROTTLE_COOLDOWN', 'AUTO_PAUSED'));
ALTER TABLE seed_placement_logs ADD COLUMN IF NOT EXISTS message_id TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS uq_placement_msg ON seed_placement_logs (sender_id, message_id)
  WHERE message_id IS NOT NULL;
