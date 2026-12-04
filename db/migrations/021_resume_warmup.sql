-- PR #41: owner decision 2026-12-04. Warm-up mailboxes paused by the old 0.10% rule go back to WARMUP, with an audit row each.
-- Only status is changed (warmup_day, placement history and the PR #23 graduation floor are untouched). ACTIVE mailboxes are never touched.
SELECT set_config('app.current_tenant_id', 'agency_self', true);
WITH moved AS (
  UPDATE sender_accounts SET status = 'WARMUP', updated_at = now()
   WHERE status = 'AUTO_PAUSED' AND tenant_id = 'agency_self'
     AND split_part(email, '@', 1) IN ('sameer.itcodlab.com', 'shobhit.itcodlab.com', 'yashvi.itcodlab.com', 'tanu.itcodlab.com')
  RETURNING id
)
INSERT INTO admin_audit_log (tenant_id, actor_email, action, target_id, metadata_json)
SELECT 'agency_self', 'owner-approved', 'RESUME_WARMUP', id::text, '{"reason": "PR40 warm-up spam rule", "was": "AUTO_PAUSED"}'::jsonb FROM moved;
