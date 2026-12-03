/** ntfy parity (PR #32). One job: phone alerts count as connected when EITHER the dashboard (Vercel) or the workers (GitHub) have a target. */
import { withTenant } from "../db/tx";
import { ntfyTarget } from "../ntfy";

export async function loadNtfy(tenant: string): Promise<{ dashboard: boolean; workers: boolean; connected: boolean }> {
  const dashboard = ntfyTarget() !== null;
  let workers = false;
  try {
    workers = await withTenant(tenant, async (c) => (await c.query("SELECT metrics_json->>'ntfy_ok' AS ok FROM dashboard_daily_rollups ORDER BY rollup_date_utc DESC LIMIT 1")).rows[0]?.ok === "true", true);
  } catch { /* the card then shows the dashboard side only */ }
  return { dashboard, workers, connected: dashboard || workers };
}
