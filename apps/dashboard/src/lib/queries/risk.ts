/** Risk Shield data (PR #42). One job: the live (OPEN / ACKNOWLEDGED) alerts from system_risk_alerts, newest first. */
import { withTenant } from "../db/tx";
import type { RiskAlert } from "../risk-types";

export type { RiskAlert };

export async function loadRisks(tenant: string): Promise<RiskAlert[]> {
  return withTenant(tenant, async (c) => (await c.query(
    "SELECT id, severity, category, title, detail_safe, status, first_seen_at, last_seen_at FROM system_risk_alerts WHERE status <> 'RESOLVED' " +
      "ORDER BY CASE severity WHEN 'CRITICAL' THEN 0 WHEN 'WARN' THEN 1 ELSE 2 END, last_seen_at DESC LIMIT 20")).rows, true);
}
