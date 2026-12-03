/** Bulk Add Mailboxes, step 2 (DS2, DS3, SD3, SD4). One job: add each valid line on its own; one bad line never stops the rest. */
import type { Actor } from "../auth/actor";
import { clampDailyLimit } from "../limits";
import { addSenderFlow } from "./add-sender-flow";
import { duplicates, parseBulk, type BulkRow } from "./bulk-parse";
import { runMutation, type Outcome } from "./outcome";

export type BulkResult = { n: number; email: string; ok: boolean; reason: string };
export type Deps = { add: (a: Actor, r: BulkRow) => Promise<Outcome>; promote: (a: Actor, r: BulkRow) => Promise<Outcome> };

export const real: Deps = {
  add: (a, r) => addSenderFlow(a, { email: r.email, provider: r.provider, geoPool: r.geoPool, displayName: r.displayName, password: r.password }),
  /** The row was just inserted in INCUBATION; move it to WARMUP with the (re-clamped) cap, audited in the same transaction. */
  promote: (a, r) => runMutation(a, "BULK_SET_SENDER", null, async (c) => {
    const cap = clampDailyLimit(r.provider, r.cap);
    const u = await c.query("UPDATE sender_accounts SET status = 'WARMUP', daily_limit = $2, updated_at = now() WHERE email = lower($1) AND status = 'INCUBATION' RETURNING id", [r.email, cap]);
    return { code: u.rowCount ? "WARMUP_SET" : "NOT_ALLOWED", meta: { to_status: "WARMUP", to_cap: cap } };
  }),
};

async function one(actor: Actor, r: BulkRow, deps: Deps): Promise<BulkResult> {
  const base = { n: r.n, email: r.email };
  if (r.error) return { ...base, ok: false, reason: r.error };
  try {
    const added = await deps.add(actor, r);
    if (added.code !== "SENDER_ADDED") return { ...base, ok: false, reason: added.code };
    const set = await deps.promote(actor, r);
    return set.code === "WARMUP_SET" ? { ...base, ok: true, reason: `WARMUP, cap ${r.cap}, ${r.geoPool}` } : { ...base, ok: false, reason: `ADDED_BUT_${set.code}` };
  } catch {
    return { ...base, ok: false, reason: "ERROR" };
  }
}

/** Five lines at a time so the live SMTP + IMAP checks stay inside the serverless time limit. */
export async function bulkAdd(actor: Actor, text: string, deps: Deps = real): Promise<BulkResult[]> {
  const rows = duplicates(parseBulk(text));
  const out: BulkResult[] = [];
  for (let i = 0; i < rows.length; i += 5) out.push(...(await Promise.all(rows.slice(i, i + 5).map((r) => one(actor, r, deps)))));
  return out;
}
