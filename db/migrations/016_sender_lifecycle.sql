-- PR #29: mailbox control panel. PAUSED (remembers where it came from) and REMOVED (archived: password wiped, history kept).
ALTER TABLE sender_accounts ADD COLUMN IF NOT EXISTS paused_from TEXT;
ALTER TABLE sender_accounts DROP CONSTRAINT IF EXISTS sender_accounts_status_check;
ALTER TABLE sender_accounts ADD CONSTRAINT sender_accounts_status_check CHECK (status IN
  ('ACTIVE', 'WARMUP', 'STANDBY', 'INCUBATION', 'AUTH_PAUSED', 'THROTTLE_COOLDOWN', 'AUTO_PAUSED', 'PAUSED', 'REMOVED'));
