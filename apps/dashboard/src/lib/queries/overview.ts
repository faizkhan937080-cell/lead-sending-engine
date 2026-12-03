/** Screen 1 data (DS1, SD1, SD6, SD17, SD18). One job: ONE read-only transaction with indexed, bounded queries. */
import { withTenant } from "../db/tx";
import { evaluate, type DiagInput } from "../diagnostics";

type Metrics = Record<string, any>;

const num = (v: unknown): number => Number(v) || 0;
const one = async (c: any, sql: string, p: unknown[] = []) => (await c.query(sql, p)).rows[0] ?? {};

async function diagnostics(c: any, m: Metrics): Promise<DiagInput> {
  const boxes: any[] = m.mailboxes ?? [];
  const sent = boxes.reduce((a, b) => a + num(b.sent_14d), 0);
  const bounced = boxes.reduce((a, b) => a + (num(b.sent_14d) * num(b.bounce_rate_14d_pct)) / 100, 0);
  const spam = await one(c, "SELECT count(*)::int AS n, count(*) FILTER (WHERE placement = 'SPAM')::int AS s FROM seed_placement_logs WHERE tested_at_utc > now() - interval '14 days'");
  const beat = await one(c, "SELECT floor(extract(epoch FROM (now() - greatest((SELECT max(seen_at_utc) FROM inbox_seen), (SELECT max(updated_at) FROM dashboard_daily_rollups)))) / 60)::int AS m");
  const sync = await one(c, "SELECT extract(epoch FROM (now() - max(last_synced_at))) / 3600 AS h FROM sync_checkpoints WHERE tab_name <> 'Do_Not_Contact'");
  const dead = await one(c, "SELECT (SELECT count(*) FROM sync_dead_letter)::float AS d, (SELECT count(*) FROM leads)::float AS l");
  const dnc = await one(c, "SELECT (SELECT count(*) FROM suppression_list WHERE id > coalesce((SELECT max(last_synced_row) FROM sync_checkpoints WHERE tab_name = 'Do_Not_Contact'), 0))::int AS lag, (SELECT extract(epoch FROM (now() - max(last_synced_at))) / 3600 FROM sync_checkpoints WHERE tab_name = 'Do_Not_Contact') AS h");
  const bad = await one(c, "SELECT count(*)::int AS n FROM leads WHERE status = 'CONTACTED' AND country_iso2 IS NOT NULL AND upper(country_iso2) NOT IN ('US', 'IN', 'UK', 'GB')");
  const fleet = await one(c, "SELECT count(*) FILTER (WHERE status = 'AUTH_PAUSED')::int AS a, count(*) FILTER (WHERE status = 'INCUBATION')::int AS i FROM sender_accounts");
  return {
    guardOk: m.guard_ok ?? null, complianceOk: m.compliance_ok ?? null, badCountry: num(bad.n),
    bouncePct: sent ? (100 * bounced) / sent : 0, spamPct: num(spam.n) ? (100 * num(spam.s)) / num(spam.n) : null,
    heartbeatMin: beat.m === null || beat.m === undefined ? null : num(beat.m),
    syncAgeHours: sync.h === null || sync.h === undefined ? null : num(sync.h),
    deadLetterPct: num(dead.l) ? (100 * num(dead.d)) / num(dead.l) : 0, driveOk: m.drive_ok ?? null,
    dncLag: num(dnc.lag), dncAgeHours: dnc.h === null || dnc.h === undefined ? null : num(dnc.h),
    authPaused: num(fleet.a), incubating: num(fleet.i),
  };
}

export async function loadOverview(tenant: string) {
  return withTenant(tenant, async (c) => {
    const roll = await one(c, "SELECT metrics_json, updated_at FROM dashboard_daily_rollups ORDER BY rollup_date_utc DESC LIMIT 1");
    const m: Metrics = roll.metrics_json ?? {};
    const flags = Object.fromEntries((await c.query("SELECT key, value FROM system_config WHERE key IN ('GLOBAL_SEND_ENABLED', 'DRY_RUN', 'APPROVAL_MODE')")).rows.map((r) => [r.key, r.value === "true"]));
    const unread = await one(c, "SELECT count(*)::int AS n FROM approval_queue WHERE status = 'PENDING' AND read_at_utc IS NULL AND archived_at_utc IS NULL");
    const crm = (await c.query("SELECT coalesce(deal_stage, 'NONE') AS stage, count(*)::int AS n FROM leads WHERE deal_stage IS NOT NULL GROUP BY 1")).rows;
    const senders = (await c.query("SELECT status, count(*)::int AS n FROM sender_accounts WHERE status <> 'REMOVED' GROUP BY 1")).rows;
    const sync = await one(c, "SELECT max(last_synced_at) AS at FROM sync_checkpoints WHERE tab_name <> 'Do_Not_Contact'");
    const countries = (await c.query("SELECT CASE upper(l.country_iso2) WHEN 'GB' THEN 'UK' ELSE upper(l.country_iso2) END AS country, count(*) FILTER (WHERE m.status IN ('SENT', 'BOUNCED'))::int AS sent, count(*) FILTER (WHERE m.status = 'BOUNCED')::int AS bounced, count(DISTINCT l.id) FILTER (WHERE l.status IN ('REPLIED', 'PAUSED_REFERRAL'))::int AS replied FROM outreach_messages m JOIN leads l ON l.id = m.lead_id WHERE m.sent_at_utc > now() - interval '14 days' GROUP BY 1")).rows;
    const total = await one(c, "SELECT count(*)::int AS n FROM outreach_messages WHERE status IN ('SENT', 'BOUNCED')");
    const checks = evaluate(await diagnostics(c, m));
    return { metrics: m, rolledUpAt: roll.updated_at ?? null, flags, unread: num(unread.n), crm, senders, syncedAt: sync.at ?? null, checks, countries, allTimeSent: num(total.n) };
  }, true);
}
