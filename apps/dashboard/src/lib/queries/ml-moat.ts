/** Data Moat stats (PR #34). One job: row counts, 7-day growth, schema version and a live PII-free check over the three ml_* tables. */
import { withTenant } from "../db/tx";

export type Moat = { total: number; perTable: Record<string, number>; added7d: number; growthPct: number | null; schema: number; piiFree: boolean };
const TABLES = ["ml_outreach_outcomes", "ml_deliverability_snapshots", "ml_human_feedback"] as const;
const EMAIL_LIKE = "[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+";

export async function loadMoat(tenant: string): Promise<Moat> {
  return withTenant(tenant, async (c) => {
    const perTable: Record<string, number> = {};
    let total = 0, added7d = 0, schema = 1, bad = 0;
    for (const t of TABLES) {
      const r = (await c.query(`SELECT count(*)::int AS n, count(*) FILTER (WHERE recorded_at > now() - interval '7 days')::int AS w, coalesce(max(schema_version), 1)::int AS v FROM ${t}`)).rows[0];
      perTable[t] = r.n; total += r.n; added7d += r.w; schema = Math.max(schema, r.v);
    }
    bad += (await c.query(`SELECT count(*)::int AS n FROM ml_human_feedback WHERE metadata_json::text ~ $1`, [EMAIL_LIKE])).rows[0].n;
    bad += (await c.query(`SELECT count(*)::int AS n FROM ml_outreach_outcomes WHERE entity_hash !~ '^[0-9a-f]{32}$'`)).rows[0].n;
    bad += (await c.query(`SELECT count(*)::int AS n FROM ml_deliverability_snapshots WHERE sender_hash !~ '^[0-9a-f]{32}$'`)).rows[0].n;
    const before = total - added7d;
    return { total, perTable, added7d, growthPct: before > 0 ? Math.round((added7d / before) * 100) : null, schema, piiFree: bad === 0 };
  }, true);
}
