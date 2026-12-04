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
  bots: "Automated / Bots",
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
  bots: `a.intent_class = 'BOT' AND ${NOISE} AND a.archived_at_utc IS NULL`,
};
export const isView = (v: string): v is ViewKey => v in VIEWS;
const FROM = "approval_queue a LEFT JOIN leads l ON l.id = a.lead_id LEFT JOIN sender_accounts s ON s.id = a.sender_id";

export async function loadInbox(tenant: string, view: ViewKey, before?: number, mailbox?: number) {
  const rows = await withTenant(tenant, async (c) => (await c.query(
    `SELECT a.id, a.lead_id, a.intent_class, a.status, a.tag, a.latest_msg_id, a.created_at, a.read_at_utc, a.snoozed_until_utc,
            left(a.reply_visible_text, 300) AS preview, l.full_name, l.company_name, l.status AS lead_status, l.deal_stage,
            s.email AS mailbox, (SELECT max(o.touch_number) FROM outreach_messages o WHERE o.lead_id = a.lead_id AND o.status = 'SENT' AND o.touch_number < 100) AS last_touch,
            a.bot_probability, a.bot_type, a.bot_evidence, a.bot_override, a.bot_referral->>'email' IS NOT NULL AS has_referral, a.bot_referral->>'name' AS referral_name
       FROM ${FROM}
      WHERE ${WHERE[view]} AND ($1::bigint IS NULL OR a.id < $1) AND ($2::bigint IS NULL OR a.sender_id = $2) ORDER BY a.id DESC LIMIT ${PAGE + 1}`, [before ?? null, mailbox ?? null])).rows, true);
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

/** One chronological thread (our emails, their replies, the owner's hand-typed replies) plus the latest delivery state. */
export async function loadTimeline(tenant: string, approvalId: number) {
  return withTenant(tenant, async (c) => {
    const item = (await c.query("SELECT a.lead_id, a.reply_visible_text, a.intent_class, a.created_at, a.latest_msg_id, a.status, a.sender_id, a.bot_probability, a.bot_type, a.bot_evidence, s.email AS mailbox, s.display_name AS sender_name, l.email_lower AS lead_email FROM approval_queue a LEFT JOIN sender_accounts s ON s.id = a.sender_id LEFT JOIN leads l ON l.id = a.lead_id WHERE a.id = $1", [approvalId])).rows[0];
    const ai = (await c.query("SELECT level, ref, mode FROM ai_reply_settings WHERE level = 'GLOBAL' OR (level = 'MAILBOX' AND ref = $1) OR (level = 'THREAD' AND ref = $2)", [String(item?.sender_id ?? ""), String(approvalId)])).rows;
    const pick = (lv: string) => (ai.find((r) => r.level === lv)?.mode ?? null) as "AI_AUTO" | "MANUAL" | null;
    const toggles = { global: pick("GLOBAL") ?? "MANUAL", mailbox: pick("MAILBOX") ?? "MANUAL", thread: pick("THREAD") ?? "AI_AUTO" } as const;
    if (!item?.lead_id) return { toggles, item: item ?? null, lead: null, emails: [], replies: [], thread: [], delivery: null, subject: "" };
    const lead = (await c.query("SELECT id, full_name, company_name, signal_category, source_platform, lead_score, linkedin_note_at_utc, status, deal_stage, audit_fact FROM leads WHERE id = $1", [item.lead_id])).rows[0];
    const emails = (await c.query("SELECT touch_number, subject, left(body_text, 1500) AS body, status, sent_at_utc FROM outreach_messages WHERE lead_id = $1 ORDER BY touch_number LIMIT 20", [item.lead_id])).rows;
    const replies = (await c.query("SELECT id, intent_class, left(reply_visible_text, 1500) AS reply_visible_text, created_at FROM approval_queue WHERE lead_id = $1 ORDER BY id LIMIT 20", [item.lead_id])).rows;
    const first = emails.find((e) => e.touch_number < 100)?.subject ?? "";
    const thread = [
      ...emails.filter((e) => e.status === "SENT").map((e) => ({ at: e.sent_at_utc, from: item.mailbox, to: item.lead_email, subject: e.subject ?? "", body: e.body ?? "", kind: (e.touch_number >= 900 ? "YOU" : "US") as "YOU" | "US", label: e.touch_number >= 900 ? "Your reply" : e.touch_number === 1 ? "Email 1" : `Follow-up ${e.touch_number - 1}` })),
      ...replies.map((r) => ({ at: r.created_at, from: item.lead_email, to: item.mailbox, subject: `Re: ${first}`, body: r.reply_visible_text ?? "", kind: "LEAD" as const, label: "Lead reply" })),
    ].sort((x, y) => new Date(x.at).getTime() - new Date(y.at).getTime());
    const delivery = (await c.query("SELECT status, result, created_at_utc, finished_at_utc FROM dashboard_commands WHERE command = 'SEND_REPLY' AND payload_json->>'approval_id' = $1 ORDER BY id DESC LIMIT 1", [String(approvalId)])).rows[0] ?? null;
    return { toggles, item, lead, emails, replies, thread, delivery, subject: first ? `Re: ${first}` : "" };
  }, true);
}
