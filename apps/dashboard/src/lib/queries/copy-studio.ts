/** Copy Studio data (PR #31). One job: angles, templates and per-angle results in ONE read-only transaction. */
import { withTenant } from "../db/tx";
import type { Kind } from "../copy-lint";

export type Angle = { angle_key: string; label: string; enabled: boolean; sent: number; replies: number; positive: number; positivePct: number };
export type Template = { id: number; angle_key: string; kind: Kind; body: string; enabled: boolean };
export type LeadOption = { id: number; company: string; first: string };

export async function loadStudio(tenant: string) {
  return withTenant(tenant, async (c) => {
    const angles = (await c.query("SELECT angle_key, label, enabled FROM copy_angles ORDER BY angle_key LIMIT 50")).rows;
    const stats = (await c.query("SELECT angle_id, sum(sent_count)::int AS sent, sum(positive_replies)::int AS positive FROM copy_brain_stats GROUP BY 1")).rows;
    const replies = (await c.query(
      "SELECT m.copy_angle_id AS angle_id, count(DISTINCT l.id)::int AS n FROM outreach_messages m JOIN leads l ON l.id = m.lead_id " +
        "WHERE m.copy_angle_id IS NOT NULL AND l.status IN ('REPLIED', 'HUMAN_HANDOFF', 'PAUSED_REFERRAL') GROUP BY 1")).rows;
    const sent = (await c.query("SELECT copy_angle_id AS angle_id, count(*)::int AS n FROM outreach_messages WHERE copy_angle_id IS NOT NULL AND status IN ('SENT', 'BOUNCED') GROUP BY 1")).rows;
    const templates = (await c.query("SELECT id, angle_key, kind, body, enabled FROM copy_templates ORDER BY id LIMIT 500")).rows as Template[];
    const leads = (await c.query("SELECT id, company_name, full_name FROM leads WHERE company_name IS NOT NULL ORDER BY id DESC LIMIT 8")).rows;
    const find = (rows: any[], k: string, f: string) => Number(rows.find((r) => r.angle_id === k)?.[f] ?? 0);
    return {
      angles: angles.map((a): Angle => {
        const s = Math.max(find(sent, a.angle_key, "n"), find(stats, a.angle_key, "sent"));
        const positive = find(stats, a.angle_key, "positive");
        return { ...a, sent: s, replies: find(replies, a.angle_key, "n"), positive, positivePct: s ? Math.round((1000 * positive) / s) / 10 : 0 };
      }),
      templates,
      leads: leads.map((l): LeadOption => ({ id: Number(l.id), company: String(l.company_name).slice(0, 60), first: String(l.full_name ?? "").split(/\s+/)[0] || "there" })),
    };
  }, true);
}
