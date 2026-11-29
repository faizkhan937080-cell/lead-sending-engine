/** Screen 2 data (SD2, SD11, SD13, SD15). One job: cursor-paginated reply views and the prospect timeline. */
import { withTenant } from "../db/tx";
import { minutesSince, slaBand } from "../sla";

export const VIEWS = {
  hot: "Hot Unread",
  pricing: "Pricing / Audit",
  untracked: "Untracked / Off-Thread",
  snoozed: "Snoozed / OOO",
} as const;
export type ViewKey = keyof typeof VIEWS;
export const PAGE = 50;

const LIVE = "a.archived_at_utc IS NULL AND (a.snoozed_until_utc IS NULL OR a.snoozed_until_utc <= now())";
const WHERE: Record<ViewKey, string> = {
  hot: `a.status = 'PENDING' AND a.read_at_utc IS NULL AND a.intent_class IN ('POSITIVE', 'QUESTION', 'REFERRAL_HOT') AND ${LIVE}`,
  pricing: `a.status = 'PENDING' AND a.reply_visible_text ~* '(pric|cost|quote|budget|audit|proposal)' AND ${LIVE}`,
  untracked: `(a.status = 'UNTRACKED' OR a.intent_class = 'UNTRACKED') AND a.archived_at_utc IS NULL`,
  snoozed: "(a.snoozed_until_utc > now() OR a.intent_class = 'OOO') AND a.archived_at_utc IS NULL",
};
export const isView = (v: string): v is ViewKey => v in VIEWS;

export async function loadInbox(tenant: string, view: ViewKey, before?: number) {
  const rows = await withTenant(tenant, async (c) => (await c.query(
    `SELECT a.id, a.lead_id, a.intent_class, a.status, a.tag, a.latest_msg_id, a.created_at, a.read_at_utc, a.snoozed_until_utc,
            left(a.reply_visible_text, 300) AS preview, l.full_name, l.company_name
       FROM approval_queue a LEFT JOIN leads l ON l.id = a.lead_id
      WHERE ${WHERE[view]} AND ($1::bigint IS NULL OR a.id < $1) ORDER BY a.id DESC LIMIT ${PAGE + 1}`, [before ?? null])).rows, true);
  const page = rows.slice(0, PAGE).map((r) => {
    const waited = minutesSince(r.created_at);
    return { ...r, waited, band: slaBand(waited) };
  });
  return { items: page, next: rows.length > PAGE ? page[page.length - 1].id : null };
}

export async function viewCounts(tenant: string): Promise<Record<ViewKey, number>> {
  return withTenant(tenant, async (c) => {
    const sql = (Object.keys(WHERE) as ViewKey[]).map((k) => `(SELECT count(*)::int FROM approval_queue a WHERE ${WHERE[k]}) AS ${k}`).join(", ");
    return (await c.query(`SELECT ${sql}`)).rows[0];
  }, true);
}

/** SD15: P1 signal -> cold emails -> LinkedIn note -> website/cal.com -> replies, for one approval item. */
export async function loadTimeline(tenant: string, approvalId: number) {
  return withTenant(tenant, async (c) => {
    const item = (await c.query("SELECT lead_id, reply_visible_text, intent_class, created_at, latest_msg_id, status FROM approval_queue WHERE id = $1", [approvalId])).rows[0];
    if (!item?.lead_id) return { item: item ?? null, lead: null, emails: [], replies: [] };
    const lead = (await c.query("SELECT id, full_name, company_name, signal_category, source_platform, lead_score, linkedin_note_at_utc, status FROM leads WHERE id = $1", [item.lead_id])).rows[0];
    const emails = (await c.query("SELECT touch_number, subject, status, sent_at_utc FROM outreach_messages WHERE lead_id = $1 ORDER BY touch_number LIMIT 12", [item.lead_id])).rows;
    const replies = (await c.query("SELECT id, intent_class, reply_visible_text, created_at FROM approval_queue WHERE lead_id = $1 ORDER BY id LIMIT 20", [item.lead_id])).rows;
    return { item, lead, emails, replies };
  }, true);
}
