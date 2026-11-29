"""The PR #1 brief as data: every table and its exact column set."""
T = "tenant_id"
CONTRACT = {
    "leads": [
        "id", T, "lead_id_ext", "email_lower", "person_fingerprint", "full_name", "role_title",
        "department_track", "company_name", "company_domain", "industry_tag", "country_iso2",
        "state_or_city", "verification_tier", "mx_provider", "source_platform", "signal_category",
        "evidence_snippet", "audit_fact", "source_url", "extracted_at", "verified_at", "lead_score",
        "sticky_sender_id", "sequence_step", "next_send_at_utc", "status", "deal_stage",
        "deal_value_usd", "created_at", "updated_at"],
    "sender_accounts": [
        "id", T, "email", "display_name", "provider", "auth_type", "sender_credentials_enc",
        "geo_pool", "esp_group", "auto_saves_sent", "status", "daily_limit", "daily_sent_utc",
        "counted_utc_date", "warmup_day", "last_seen_uid", "throttle_until_utc", "created_at",
        "updated_at"],
    "outreach_messages": [
        "id", T, "lead_id", "sender_id", "touch_number", "subject", "body_text",
        "message_id_header", "in_reply_to", "copy_angle_id", "status", "counted_utc_date",
        "locked_at_utc", "sent_at_utc", "soft_bounce_count", "next_retry_at_utc"],
    "approval_queue": [
        "id", T, "lead_id", "sender_id", "latest_msg_id", "from_email", "reply_visible_text",
        "reply_full_text", "intent_class", "draft_body", "gmail_draft_uid", "action_uuid",
        "sla_due_at_utc", "status", "created_at"],
    "copy_brain_stats": [
        "id", T, "angle_id", "region", "industry_tag", "department_track", "signal_category",
        "sent_count", "positive_replies", "negative_optouts", "booked_calls", "pipeline_usd",
        "status", "updated_at"],
    "suppression_list": [
        "id", T, "suppression_tier", "scope", "email_lower", "company_domain", "email_sha256",
        "reason", "created_at"],
    "sync_checkpoints": [
        "sheet_id", "tab_name", "last_synced_row", "last_row_hash", "last_synced_at"],
    "sync_dead_letter": ["id", "sheet_id", "row_number", "raw_payload_json", "error_reason",
                         "created_at"],
    "company_locks": [T, "company_domain", "locked_by_lead_id", "locked_until_utc"],
    "mx_domain_cache": ["domain", "mx_provider", "is_seg", "checked_at_utc"],
    "system_config": ["key", "value", "updated_at"],
    "seed_placement_logs": ["id", "sender_id", "domain", "placement", "tested_at_utc"],
    "dashboard_daily_rollups": ["rollup_date_utc", T, "metrics_json", "updated_at"],
    "admin_audit_log": ["id", T, "actor_email", "action", "target_id", "metadata_json",
                        "created_at_utc"],
    "organizations": [T, "name", "plan_tier", "credits_remaining", "status", "created_at"],
    "users": ["id", T, "email", "role", "created_at"],
    "subscriptions": ["id", T, "provider", "plan_id", "status", "current_period_end", "created_at"],
    "tool_runs": ["id", T, "tool_name", "credits_used", "created_at"],
}
