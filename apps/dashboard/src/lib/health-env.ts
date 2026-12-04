/** Live environment health (PR #42). One job: the /api/health/env facts. Booleans, counts and a file name only: never a secret value. */
import { timingSafeEqual } from "node:crypto";
import { homeTenant } from "./env";
import { withTenant } from "./db/tx";
import { ntfyTarget } from "./ntfy";

type Env = Record<string, string | undefined>;
export type HealthEnv = {
  db_ok: boolean; latest_migration: string | null; safety_guard_ok: boolean | null; gemini_configured: boolean; gemini_model_live_ok: boolean | null;
  ntfy_configured: boolean; anthropic_key_configured: boolean; v_live_senders_clean: boolean | null; open_risk_alerts_count: number | null;
  approved_leads_count: number | null; checked_at: string;
};

/** Header token check for the post-deploy smoke job. A missing or short server token never matches. */
export function tokenOk(given: string | null, env: Env = process.env): boolean {
  const want = (env.HEALTH_CHECK_TOKEN ?? "").trim();
  if (want.length < 16 || !given) return false;
  const a = Buffer.from(given), b = Buffer.from(want);
  return a.length === b.length && timingSafeEqual(a, b);
}

/** 200 from the Gemini model endpoint = the configured Copilot model still exists (catches a retired-model 404). */
export async function geminiLive(env: Env = process.env, doFetch: typeof fetch = fetch): Promise<boolean | null> {
  const key = (env.GEMINI_API_KEY ?? "").trim();
  if (!key) return null;
  const model = (env.GEMINI_MODEL ?? "").trim().replace(/[^a-z0-9.-]/gi, "") || "gemini-2.5-flash";
  try {
    const r = await doFetch(`https://generativelanguage.googleapis.com/v1beta/models/${model}`, { headers: { "x-goog-api-key": key }, signal: AbortSignal.timeout(5000) });
    return r.status === 200;
  } catch { return false; }
}

export async function healthEnv(env: Env = process.env, doFetch: typeof fetch = fetch): Promise<HealthEnv> {
  const base = { gemini_configured: Boolean((env.GEMINI_API_KEY ?? "").trim()), ntfy_configured: ntfyTarget(env) !== null,
    anthropic_key_configured: Boolean((env.ANTHROPIC_API_KEY ?? "").trim()), checked_at: new Date().toISOString() };
  const gemini = await geminiLive(env, doFetch);
  try {
    const db = await withTenant(homeTenant(), async (c) => {
      const one = async (sql: string) => (await c.query(sql)).rows[0] ?? {};
      return {
        mig: await one("SELECT max(name) AS v FROM schema_migrations"),
        guard: await one("SELECT (metrics_json->>'guard_ok')::boolean AS v FROM dashboard_daily_rollups ORDER BY rollup_date_utc DESC LIMIT 1"),
        leaked: await one("SELECT count(*)::int AS v FROM v_live_senders WHERE status = 'REMOVED'"),
        risks: await one("SELECT count(*)::int AS v FROM system_risk_alerts WHERE status <> 'RESOLVED'"),
        approved: await one("SELECT count(*)::int AS v FROM leads WHERE status = 'APPROVED'"),
      };
    }, true);
    return { ...base, db_ok: true, latest_migration: db.mig.v ?? null, safety_guard_ok: db.guard.v ?? null, gemini_model_live_ok: gemini,
      v_live_senders_clean: db.leaked.v === 0, open_risk_alerts_count: db.risks.v ?? 0, approved_leads_count: db.approved.v ?? 0 };
  } catch {
    return { ...base, db_ok: false, latest_migration: null, safety_guard_ok: null, gemini_model_live_ok: gemini, v_live_senders_clean: null, open_risk_alerts_count: null, approved_leads_count: null };
  }
}
