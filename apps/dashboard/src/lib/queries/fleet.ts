/** Screen 3 data (SD3, SD4, SD14, DS3). One job: the sender table. the credential column is never selected. */
import { withTenant } from "../db/tx";
import { ceilingFor } from "../limits";

export const SAFE_COLUMNS =
  "id, email, display_name, provider, geo_pool, status, daily_limit, daily_sent_utc, warmup_day, throttle_until_utc";

export async function loadFleet(tenant: string) {
  return withTenant(tenant, async (c) => {
    const senders = (await c.query(`SELECT ${SAFE_COLUMNS} FROM sender_accounts WHERE status <> 'REMOVED' ORDER BY id LIMIT 50`)).rows;
    const placement = (await c.query(
      "SELECT sender_id, tested_at_utc::date AS day, round(100.0 * count(*) FILTER (WHERE placement = 'PRIMARY') / count(*), 1)::float AS inbox_pct " +
        "FROM seed_placement_logs WHERE tested_at_utc > now() - interval '14 days' GROUP BY 1, 2 ORDER BY 2")).rows;
    const bounce = (await c.query(
      "SELECT sender_id, count(*) FILTER (WHERE status IN ('SENT', 'BOUNCED'))::int AS sent, count(*) FILTER (WHERE status = 'BOUNCED')::int AS bounced " +
        "FROM outreach_messages WHERE sent_at_utc > now() - interval '14 days' GROUP BY 1")).rows;
    return senders.map((s) => ({
      ...s,
      cap: Math.min(s.daily_limit, ceilingFor(s.provider)),
      ceiling: ceilingFor(s.provider),
      trend: placement.filter((p) => p.sender_id === s.id).map((p) => p.inbox_pct),
      bouncePct: (() => { const b = bounce.find((x) => x.sender_id === s.id); return b?.sent ? Math.round((1000 * b.bounced) / b.sent) / 10 : 0; })(),
      domain: String(s.email).split("@")[1],
    }));
  }, true);
}
