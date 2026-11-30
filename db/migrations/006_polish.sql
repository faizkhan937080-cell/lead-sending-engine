-- 006_polish.sql | PR #11 | Idempotent. Additive only: never edits 001-005.

-- L6: the exact render-guard reason(s) for a COPY_ERROR row, e.g. 'spam_word' or 'word_count,link_in_email_1'.
-- Codes only, never email text (zero PII). NULL on every other status.
ALTER TABLE outreach_messages ADD COLUMN IF NOT EXISTS copy_error_reason TEXT;

-- SD12: how many subsequence emails this lead has already received (0 = none yet).
ALTER TABLE leads ADD COLUMN IF NOT EXISTS subsequence_step INTEGER NOT NULL DEFAULT 0;
