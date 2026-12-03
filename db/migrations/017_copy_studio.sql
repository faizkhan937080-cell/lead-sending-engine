-- PR #31: Copy Studio. Editable angles + templates, seeded from the code defaults (the engine falls back to code when a row is missing or disabled).
SELECT set_config('app.current_tenant_id', 'agency_self', true);
CREATE TABLE IF NOT EXISTS copy_angles (
  tenant_id TEXT NOT NULL, angle_key TEXT NOT NULL, label TEXT NOT NULL, enabled BOOLEAN NOT NULL DEFAULT TRUE,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, angle_key));
CREATE TABLE IF NOT EXISTS copy_templates (
  id BIGSERIAL PRIMARY KEY, tenant_id TEXT NOT NULL, angle_key TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('subject', 'email1', 'followup1', 'followup2', 'footer')),
  body TEXT NOT NULL CHECK (length(body) BETWEEN 1 AND 2000), enabled BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, angle_key) REFERENCES copy_angles (tenant_id, angle_key) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS ix_copy_templates_lookup ON copy_templates (tenant_id, angle_key, kind) WHERE enabled;
ALTER TABLE copy_angles ENABLE ROW LEVEL SECURITY;
ALTER TABLE copy_angles FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON copy_angles;
CREATE POLICY tenant_isolation ON copy_angles
  USING (tenant_id = current_setting('app.current_tenant_id', true))
  WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true));
ALTER TABLE copy_templates ENABLE ROW LEVEL SECURITY;
ALTER TABLE copy_templates FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON copy_templates;
CREATE POLICY tenant_isolation ON copy_templates
  USING (tenant_id = current_setting('app.current_tenant_id', true))
  WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true));
INSERT INTO copy_angles (tenant_id, angle_key, label) VALUES
  ('agency_self', 'tracking', 'Meta CAPI and tracking gap'),
  ('agency_self', 'speed', 'Site speed'),
  ('agency_self', 'hiring', 'Hiring to lead capture'),
  ('agency_self', 'funding', 'Funding to lead capture'),
  ('agency_self', 'default', 'Default first-visit markup')
ON CONFLICT DO NOTHING;
INSERT INTO copy_templates (tenant_id, angle_key, kind, body)
SELECT v.* FROM (VALUES
  ('agency_self', 'tracking', 'subject', $t$meta tracking on %company%$t$),
  ('agency_self', 'tracking', 'subject', $t$%company% site tracking$t$),
  ('agency_self', 'tracking', 'subject', $t$tracking on %company%$t$),
  ('agency_self', 'speed', 'subject', $t$%company% site speed$t$),
  ('agency_self', 'speed', 'subject', $t$load time on %company%$t$),
  ('agency_self', 'speed', 'subject', $t$speed on %company%$t$),
  ('agency_self', 'hiring', 'subject', $t$%company% hiring$t$),
  ('agency_self', 'hiring', 'subject', $t$enquiries while hiring$t$),
  ('agency_self', 'hiring', 'subject', $t$%company% new hires$t$),
  ('agency_self', 'funding', 'subject', $t$%company% growth plans$t$),
  ('agency_self', 'funding', 'subject', $t$after the funding$t$),
  ('agency_self', 'funding', 'subject', $t$%company% next phase$t$),
  ('agency_self', 'default', 'subject', $t$quick note on %company%$t$),
  ('agency_self', 'default', 'subject', $t$%company% website note$t$),
  ('agency_self', 'default', 'subject', $t$a note on %company%$t$),
  ('agency_self', 'default', 'email1', $t$%observation%. %why%

I can {send over|put together} %offer%. %proof%

%ask%$t$),
  ('agency_self', 'default', 'email1', $t$%observation%.

%why% I can {share|send over} %offer%. %proof%

%ask%$t$),
  ('agency_self', 'default', 'email1', $t$%observation%. %why%

I can {put together|send over} %offer% for you. %proof%

%ask%$t$),
  ('agency_self', 'default', 'followup1', $t${Quick follow-up|Circling back} on my note about %company%. I can still send over %offer%, and there is no commitment either way. {Our recent work is at itcodlab.com|You can see how we work at itcodlab.com}. %cta%$t$),
  ('agency_self', 'default', 'followup2', $t${Closing the loop|Last note from me} on %company%. If %area% is not a priority right now, no problem at all, and I will stop writing. If it is, reply with one word and I will send over %offer% within a day. {Either way, wishing you a strong quarter|Either way, all the best}.$t$),
  ('agency_self', 'default', 'footer', $t${Not relevant|Not a fit}? Just say the word and I {won't|will not} follow up.$t$),
  ('agency_self', 'default', 'footer', $t$If this {isn't|is not} on your radar right now, let me know and I'll close the loop.$t$),
  ('agency_self', 'default', 'footer', $t${No worries|No hard feelings} if the timing is off. A short no is all I need and I'll {leave it there|drop it}.$t$),
  ('agency_self', 'default', 'footer', $t$If you'd rather not hear from me, tell me and I'll {take you off my list|remove you} {today|right away}.$t$),
  ('agency_self', 'default', 'footer', $t${Not the right person|Wrong person}? Say so and I'll {stop writing|leave you be}.$t$),
  ('agency_self', 'default', 'footer', $t$If this missed the mark, a one-line reply is enough and I won't {write again|follow up}.$t$),
  ('agency_self', 'default', 'footer', $t$Prefer no more notes like this? {Let me know|Tell me} and {that's it|consider it done}.$t$),
  ('agency_self', 'default', 'footer', $t${Happy to step back|Glad to step back} if now isn't the time. Just let me know.$t$)
) AS v(tenant_id, angle_key, kind, body)
WHERE NOT EXISTS (SELECT 1 FROM copy_templates);
