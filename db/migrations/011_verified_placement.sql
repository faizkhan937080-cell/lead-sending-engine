-- PR #25: a mailbox may send cold email only while verified_placement_pass is true.
-- It is set by the graduation gate and refreshed every warm-up run from the live placement window (>= 95% inbox).
ALTER TABLE sender_accounts ADD COLUMN IF NOT EXISTS verified_placement_pass BOOLEAN NOT NULL DEFAULT FALSE;
