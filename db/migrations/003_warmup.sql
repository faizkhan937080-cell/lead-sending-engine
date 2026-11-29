-- PR #3: one warm-up day per sender per UTC day (L9). Idempotent.
ALTER TABLE sender_accounts ADD COLUMN IF NOT EXISTS last_warmup_utc_date DATE;
