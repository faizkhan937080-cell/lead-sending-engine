-- PR #27: the dashboard queues SEND_REPLY (a human-typed, threaded reply); the worker sends it with the sender's own login.
ALTER TABLE dashboard_commands DROP CONSTRAINT IF EXISTS dashboard_commands_command_check;
ALTER TABLE dashboard_commands ADD CONSTRAINT dashboard_commands_command_check
  CHECK (command IN ('APPROVE_SEND', 'REVERSE_DNC', 'SYNC_NOW', 'ERASE_LEAD', 'ADD_SUPPRESSION', 'SET_SENDER', 'SEND_REPLY'));
