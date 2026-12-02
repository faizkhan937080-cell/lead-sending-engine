-- PR #14: the dashboard "Add to Suppression" form queues an ADD_SUPPRESSION command.
-- Idempotent: dropping the unnamed CHECK by its default name and re-adding it is safe to run twice.
ALTER TABLE dashboard_commands DROP CONSTRAINT IF EXISTS dashboard_commands_command_check;
ALTER TABLE dashboard_commands ADD CONSTRAINT dashboard_commands_command_check
  CHECK (command IN ('APPROVE_SEND', 'REVERSE_DNC', 'SYNC_NOW', 'ERASE_LEAD', 'ADD_SUPPRESSION'));
