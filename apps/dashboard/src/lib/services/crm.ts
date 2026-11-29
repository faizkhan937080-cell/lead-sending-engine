/** Mini CRM actions (C2, C4, C7). One job: move a deal, set its value, tick the LinkedIn note. */
import type { Tx } from "../db/tx";
import type { Outcome } from "./outcome";

export const STAGES = ["INTERESTED", "CALL_BOOKED", "PROPOSAL", "WON", "LOST"] as const;
export const CURRENCIES = ["USD", "INR"] as const;

export async function moveStage(c: Tx, leadId: number, stage: string): Promise<Outcome> {
  if (!(STAGES as readonly string[]).includes(stage)) return { code: "BAD_STAGE" };
  const r = await c.query("UPDATE leads SET deal_stage = $2, updated_at = now() WHERE id = $1 RETURNING 1", [leadId, stage]);
  return { code: r.rowCount ? "MOVED" : "NOT_FOUND", meta: { stage } };
}

/** The pipeline sums USD, so rupee deals are converted once here at INR_PER_USD (set it in the environment). */
export function toUsd(amount: number, currency: string, inrPerUsd = Number(process.env.INR_PER_USD) || 85): number {
  return currency === "INR" ? Math.round((amount / inrPerUsd) * 100) / 100 : amount;
}

export async function setDeal(c: Tx, leadId: number, amount: number, currency: string): Promise<Outcome> {
  if (!(CURRENCIES as readonly string[]).includes(currency) || !Number.isFinite(amount) || amount < 0 || amount > 1e9) {
    return { code: "BAD_AMOUNT" };
  }
  const r = await c.query(
    "UPDATE leads SET deal_amount = $2, deal_currency = $3, deal_value_usd = $4, updated_at = now() WHERE id = $1 RETURNING 1",
    [leadId, amount, currency, toUsd(amount, currency)],
  );
  return { code: r.rowCount ? "DEAL_SET" : "NOT_FOUND", meta: { currency } };
}

export async function linkedinDone(c: Tx, leadId: number): Promise<Outcome> {
  const r = await c.query("UPDATE leads SET linkedin_note_at_utc = now() WHERE id = $1 RETURNING 1", [leadId]);
  return { code: r.rowCount ? "LINKEDIN_DONE" : "NOT_FOUND" };
}
