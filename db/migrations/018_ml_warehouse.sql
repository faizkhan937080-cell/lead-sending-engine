-- PR #34: anonymized, schema-versioned ML warehouse (Data Moat). No raw PII: lead/sender are salted hashes only.
SELECT set_config('app.current_tenant_id', 'agency_self', true);
CREATE TABLE IF NOT EXISTS ml_outreach_outcomes (
  id BIGSERIAL PRIMARY KEY, tenant_id TEXT NOT NULL DEFAULT 'agency_self', schema_version INTEGER NOT NULL DEFAULT 1,
  event_key TEXT NOT NULL, event_type TEXT NOT NULL, entity_hash TEXT NOT NULL, geo_pool TEXT, signal_type TEXT,
  copy_angle TEXT, template_version TEXT, word_count INTEGER, send_hour_utc SMALLINT, send_day_of_week SMALLINT,
  sender_warmup_day INTEGER, sender_health_score NUMERIC(5, 2),
  placement_outcome TEXT NOT NULL DEFAULT 'UNKNOWN' CHECK (placement_outcome IN ('INBOX', 'SPAM', 'UNKNOWN')),
  bounced BOOLEAN NOT NULL DEFAULT FALSE, reply_category TEXT, reply_latency_mins INTEGER, deal_stage TEXT,
  pipeline_usd NUMERIC(14, 2), recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT uq_ml_outcome_event UNIQUE (tenant_id, event_key));
CREATE INDEX IF NOT EXISTS ix_ml_outcome_time ON ml_outreach_outcomes (tenant_id, recorded_at);
CREATE TABLE IF NOT EXISTS ml_deliverability_snapshots (
  id BIGSERIAL PRIMARY KEY, tenant_id TEXT NOT NULL DEFAULT 'agency_self', schema_version INTEGER NOT NULL DEFAULT 1,
  snapshot_key TEXT NOT NULL, sender_hash TEXT NOT NULL, provider_type TEXT, warmup_day INTEGER, daily_cap INTEGER,
  sent_count INTEGER, rescue_count INTEGER, inbox_rate NUMERIC(5, 2), spam_rate NUMERIC(5, 2),
  bounce_rate_14d NUMERIC(5, 2), auth_errors INTEGER, auto_paused BOOLEAN NOT NULL DEFAULT FALSE, pause_reason TEXT,
  recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(), CONSTRAINT uq_ml_snapshot UNIQUE (tenant_id, snapshot_key));
CREATE INDEX IF NOT EXISTS ix_ml_snapshot_time ON ml_deliverability_snapshots (tenant_id, recorded_at);
CREATE TABLE IF NOT EXISTS ml_human_feedback (
  id BIGSERIAL PRIMARY KEY, tenant_id TEXT NOT NULL DEFAULT 'agency_self', schema_version INTEGER NOT NULL DEFAULT 1,
  source TEXT NOT NULL CHECK (source IN ('INBOX_REPLY', 'COPY_EDIT', 'COPILOT_QA')), context_category TEXT,
  action_taken TEXT, template_used TEXT, was_edited BOOLEAN NOT NULL DEFAULT FALSE,
  rating SMALLINT CHECK (rating IN (-1, 1)), metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  recorded_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS ix_ml_feedback_time ON ml_human_feedback (tenant_id, recorded_at);
ALTER TABLE ml_outreach_outcomes ENABLE ROW LEVEL SECURITY;
ALTER TABLE ml_outreach_outcomes FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON ml_outreach_outcomes;
CREATE POLICY tenant_isolation ON ml_outreach_outcomes
  USING (tenant_id = current_setting('app.current_tenant_id', true))
  WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true));
ALTER TABLE ml_deliverability_snapshots ENABLE ROW LEVEL SECURITY;
ALTER TABLE ml_deliverability_snapshots FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON ml_deliverability_snapshots;
CREATE POLICY tenant_isolation ON ml_deliverability_snapshots
  USING (tenant_id = current_setting('app.current_tenant_id', true))
  WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true));
ALTER TABLE ml_human_feedback ENABLE ROW LEVEL SECURITY;
ALTER TABLE ml_human_feedback FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON ml_human_feedback;
CREATE POLICY tenant_isolation ON ml_human_feedback
  USING (tenant_id = current_setting('app.current_tenant_id', true))
  WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true));
