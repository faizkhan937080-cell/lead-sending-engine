-- PR #29: /inbox is leads only. Remove every saved reply that is not a real lead reply: no lead, a lead that was never
-- mailed, an automated / company / newsletter sender, or one of our own mailboxes. Safe to run again (it finds nothing).
SELECT set_config('app.current_tenant_id', 'agency_self', true);

WITH gone AS (
  DELETE FROM approval_queue a
   WHERE a.tenant_id = 'agency_self'
     AND (a.lead_id IS NULL
          OR NOT EXISTS (SELECT 1 FROM outreach_messages m WHERE m.lead_id = a.lead_id AND m.touch_number < 100)
          OR a.from_email ~* '^(no-?reply|no_reply|do-?not-?reply|newsletter|marketing|promo|promotions|notifications?|updates|mailer-daemon|postmaster|billing|alerts|news)@'
          OR a.from_email ~* '@(accounts\.|mail\.)?(google|googlemail)\.com$'
          OR EXISTS (SELECT 1 FROM sender_accounts s WHERE lower(s.email) = lower(a.from_email)))
  RETURNING 1)
INSERT INTO ops_events (tenant_id, workflow, kind, n)
SELECT 'agency_self', 'migrate', 'inbox_cleaned', count(*) FROM gone HAVING count(*) > 0;
