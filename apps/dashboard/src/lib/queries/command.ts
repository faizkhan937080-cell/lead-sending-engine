/** Command Center detail (PR #31). One job: lead funnel, today vs all-time sends, fleet summary, check timestamps and the live event feed. */
import { withTenant } from "../db/tx";
import { summarize, type FleetRow } from "../fleet-summary";
import { eventText } from "../workflows";
import { loadFleet } from "./fleet";
import { loadFleetDetail } from "./fleet-detail";

const num = (v: unknown): number => Number(v) || 0;
export const FUNNEL = ["Total", "NEW", "APPROVED", "CONTACTED", "REPLIED", "HUMAN_HANDOFF", "BOUNCED", "SUPPRESSED", "COUNTRY_BLOCKED"] as const;
const BUCKET = "CASE WHEN status LIKE 'COUNTRY_BLOCKED%' THEN 'COUNTRY_BLOCKED' WHEN status IN ('DNC', 'UNSUBSCRIBED') THEN 'SUPPRESSED' ELSE status END";

export async function loadCommand(tenant: string) {
  const [fleet, detail] = await Promise.all([loadFleet(tenant), loadFleetDetail(tenant)]);
  const rows: FleetRow[] = fleet.map((s: any) => {
    const d = detail(s.id);
    return { id: s.id, email: s.email, status: s.status, warmupDay: s.warmup_day, checks: d.checks, spanDays: d.spanDays, inboxPct: d.inboxPct, spamPct: d.spamPct, bouncePct: s.bouncePct, daily_sent_utc: s.daily_sent_utc, cap: s.cap };
  });
  const rest = await withTenant(tenant, async (c) => {
    const one = async (sql: string) => (await c.query(sql)).rows[0] ?? {};
    const counts = (await c.query(`SELECT ${BUCKET} AS s, count(*)::int AS n FROM leads GROUP BY 1`)).rows;
    const today = await one("SELECT count(*) FILTER (WHERE touch_number = 1)::int AS e1, count(*) FILTER (WHERE touch_number > 1)::int AS fu FROM outreach_messages WHERE status IN ('SENT', 'BOUNCED') AND sent_at_utc >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'");
    const all = await one("SELECT count(*) FILTER (WHERE touch_number = 1)::int AS e1, count(*) FILTER (WHERE touch_number > 1)::int AS fu FROM outreach_messages WHERE status IN ('SENT', 'BOUNCED')");
    const warm = await one("SELECT coalesce(sum(n) FILTER (WHERE created_at_utc >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'), 0)::int AS t, coalesce(sum(n), 0)::int AS a FROM ops_events WHERE kind = 'warmup_round'");
    const seen = await one("SELECT (SELECT max(tested_at_utc) FROM seed_placement_logs) AS place, (SELECT max(last_synced_at) FROM sync_checkpoints WHERE tab_name <> 'Do_Not_Contact') AS sync, (SELECT max(last_synced_at) FROM sync_checkpoints WHERE tab_name = 'Do_Not_Contact') AS dnc, (SELECT max(updated_at) FROM dashboard_daily_rollups) AS roll, (SELECT max(seen_at_utc) FROM inbox_seen) AS imap, (SELECT max(updated_at) FROM sender_accounts) AS fleet");
    const ev = (await c.query("SELECT workflow, kind, n, sender_id, created_at_utc AS at FROM ops_events ORDER BY id DESC LIMIT 20")).rows;
    const au = (await c.query("SELECT action, created_at_utc AS at FROM admin_audit_log WHERE action LIKE 'SENDER%' OR action LIKE 'MAILBOX%' OR action LIKE 'COPY%' ORDER BY id DESC LIMIT 20")).rows;
    return { counts, today, all, warm, seen, ev, au };
  }, true);
  const by = Object.fromEntries(rest.counts.map((r: any) => [r.s, num(r.n)]));
  const funnel = FUNNEL.map((k) => [k, k === "Total" ? rest.counts.reduce((a: number, r: any) => a + num(r.n), 0) : num(by[k])] as const);
  const feed = [
    ...rest.ev.map((e: any) => ({ at: e.at as string, text: eventText(e.kind, num(e.n), e.sender_id === null ? null : num(e.sender_id)) })),
    ...rest.au.map((a: any) => ({ at: a.at as string, text: `Change: ${String(a.action).toLowerCase().replaceAll("_", " ")}` })),
  ].sort((a, b) => +new Date(b.at) - +new Date(a.at)).slice(0, 20);
  const seen = rest.seen;
  const checkedAt: Record<string, string | null> = { guard: seen.roll, compliance: seen.roll, deliver: seen.place, heartbeat: seen.imap ?? seen.roll, sync: seen.sync, drive: seen.roll, dnc: seen.dnc ?? seen.sync, auth: seen.fleet };
  const sends = { today: { warm: num(rest.warm.t), e1: num(rest.today.e1), fu: num(rest.today.fu) }, all: { warm: num(rest.warm.a), e1: num(rest.all.e1), fu: num(rest.all.fu) } };
  return { funnel, sends, fleet: summarize(rows), feed, checkedAt };
}
