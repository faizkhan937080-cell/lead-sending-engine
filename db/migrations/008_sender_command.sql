-- PR #18: the dashboard Mailboxes screen queues a SET_SENDER command (status + daily cap, run by the worker).
-- Idempotent: drop the CHECK by its default name and re-add it with the new value.
ALTER TABLE dashboard_commands DROP CONSTRAINT IF EXISTS dashboard_commands_command_check;
ALTER TABLE dashboard_commands ADD CONSTRAINT dashboard_commands_command_check
  CHECK (command IN ('APPROVE_SEND', 'REVERSE_DNC', 'SYNC_NOW', 'ERASE_LEAD', 'ADD_SUPPRESSION', 'SET_SENDER'));
