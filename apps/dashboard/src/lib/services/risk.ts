/** Risk Shield actions (PR #42). One job: acknowledge one alert (it stays visible until its detector clears it). */
import type { Tx } from "../db/tx";
import type { Outcome } from "./outcome";

export async function acknowledge(c: Tx, id: number): Promise<Outcome> {
  const r = await c.query("UPDATE system_risk_alerts SET status = 'ACKNOWLEDGED' WHERE id = $1 AND status = 'OPEN' RETURNING category", [id]);
  return r.rowCount ? { code: "ACKNOWLEDGED", meta: { category: r.rows[0].category } } : { code: "NOT_OPEN" };
}
