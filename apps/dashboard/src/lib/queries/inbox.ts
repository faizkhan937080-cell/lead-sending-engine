/** Screen 2 data (SD2, SD11, SD13, SD15). One job: cursor-paginated reply views and the prospect timeline. */
import { withTenant } from "../db/tx";
import { minutesSince, slaBand, slaState } from "../sla";

export const VIEWS = {
  interested: "Interested",
  review: "Needs Review",
  referral: "Referral",
  ooo: "OOO",
  notint: "Not Interested",
  dnc: "DNC",
} as const;
export type ViewKey = keyof typeof VIEWS;
export const PAGE = 50;

/** Warm-up and system mail never reaches a human: our own mailboxes, bounces, no-reply and notification senders. */
const NOISE = `a.from_email !~* '(mailer-daemon|postmaster|no-?reply|do-?not-?reply|notification|bounce)'
  AND NOT EXISTS (SELECT 1 FROM sender_accounts s WHERE lower(s.email) = lower(a.from_email))`;
const SUPPRESSED = "l.status IN ('DNC', 'UNSUBSCRIBED')";
const OPEN = `${NOISE} AND a.archived_at_utc IS NULL AND NOT ${SUPPRESSED} AND coalesce(a.tag, '') <> 'NOT_INTERESTED'`;
const WHERE: Record<ViewKey, string> = {
  interested: `a.intent_class = 'POSITIVE' AND ${OPEN}`,
  review: `a.intent_class IN ('QUESTION', 'UNCERTAIN', 'UNTRACKED') AND ${OPEN}`,
  referral: `a.intent_class = 'REFERRAL_HOT' AND ${OPEN}`,
  ooo: `a.intent_class = 'OOO' AND ${OPEN}`,
  notint: `${NOISE} AND coalesce(a.tag, '') = 'NOT_INTERESTED' AND NOT ${SUPPRESSED}`,
  dnc: `${NOISE} AND ${SUPPRESSED}`,
};
export const isView = (v: string): v is ViewKey => v in VIEWS;
const FROM = "approval_queue a LEFT JOIN leads l ON l.id = a.lead_id";

export async function loadInbox(tenant: string, view: ViewKey, before?: number) {
  const rows = await withTenant(tenant, async (c) => (await c.query(
    `SELECT a.id, a.lead_id, a.intent_class, a.status, a.tag, a.latest_msg_id, a.created_at, a.read_at_utc, a.snoozed_until_utc,
            left(a.reply_visible_text, 300) AS preview, l.full_name, l.company_name, l.status AS lead_status, l.deal_stage
       FROM ${FROM}
      WHERE ${WHERE[view]} AND ($1::bigint IS NULL OR a.id < $1) ORDER BY a.id DESC LIMIT ${PAGE + 1}`, [before ?? null])).rows, true);
  const page = rows.slice(0, PAGE).map((r) => {
    const waited = minutesSince(r.created_at);
    return { ...r, waited, band: slaBand(waited), state: slaState(r.status, r.lead_status, waited) };
  });
  return { items: page, next: rows.length > PAGE ? page[page.length - 1].id : null };
}

export async function viewCounts(tenant: string): Promise<Record<ViewKey, number>> {
  return withTenant(tenant, async (c) => {
    const sql = (Object.keys(WHERE) as ViewKey[]).map((k) => `(SELECT count(*)::int FROM ${FROM} WHERE ${WHERE[k]}) AS ${k}`).join(", ");
    return (await c.query(`SELECT ${sql}`)).rows[0];
  }, true);
}

/** 360 view: signal, website audit, Email 1 + follow-ups with exact times, every reply, the mailbox that wrote, deal stage. */
export async function loadTimeline(tenant: string, approvalId: number) {
  return withTenant(tenant, async (c) => {
    const item = (await c.query("SELECT a.lead_id, a.reply_visible_text, a.intent_class, a.created_at, a.latest_msg_id, a.status, s.email AS mailbox FROM approval_queue a LEFT JOIN sender_accounts s ON s.id = a.sender_id WHERE a.id = $1", [approvalId])).rows[0];
    if (!item?.lead_id) return { item: item ?? null, lead: null, emails: [], replies: [] };
    const lead = (await c.query("SELECT id, full_name, company_name, signal_category, source_platform, lead_score, linkedin_note_at_utc, status, deal_stage, audit_fact FROM leads WHERE id = $1", [item.lead_id])).rows[0];
    const emails = (await c.query("SELECT touch_number, subject, left(body_text, 1200) AS body, status, sent_at_utc FROM outreach_messages WHERE lead_id = $1 ORDER BY touch_number LIMIT 12", [item.lead_id])).rows;
    const replies = (await c.query("SELECT id, intent_class, reply_visible_text, created_at FROM approval_queue WHERE lead_id = $1 ORDER BY id LIMIT 20", [item.lead_id])).rows;
    return { item, lead, emails, replies };
  }, true);
}
