/** Screen 5 data (C2, C4, C7). One job: the deal pipeline, indexed and LIMIT 50 per stage. */
import { withTenant } from "../db/tx";

export const COLUMNS = ["INTERESTED", "CALL_BOOKED", "PROPOSAL", "WON", "LOST"] as const;

export async function loadCrm(tenant: string) {
  return withTenant(tenant, async (c) => {
    const deals = (await c.query(
      "SELECT * FROM (SELECT id, full_name, company_name, deal_stage, deal_amount::float AS amount, deal_currency, lead_score, source_platform, " +
        "signal_category, linkedin_note_at_utc, row_number() OVER (PARTITION BY deal_stage ORDER BY id DESC) AS rn " +
        "FROM leads WHERE deal_stage IS NOT NULL) t WHERE rn <= 50 ORDER BY id DESC")).rows;
    const angles = (await c.query(
      "SELECT DISTINCT ON (m.lead_id) m.lead_id, m.copy_angle_id FROM outreach_messages m JOIN leads l ON l.id = m.lead_id " +
        "WHERE l.deal_stage IS NOT NULL AND m.touch_number = 1 ORDER BY m.lead_id, m.id LIMIT 200")).rows;
    const byLead = new Map(angles.map((a) => [a.lead_id, a.copy_angle_id]));
    const linkedin = (await c.query(
      "SELECT id, full_name, company_name FROM leads WHERE lead_score >= 85 AND linkedin_note_at_utc IS NULL AND status IN ('REPLIED', 'CONTACTED', 'PAUSED_REFERRAL') ORDER BY lead_score DESC, id DESC LIMIT 20")).rows;
    return { deals: deals.map((d) => ({ ...d, angle: byLead.get(d.id) ?? null })), linkedin };
  }, true);
}
