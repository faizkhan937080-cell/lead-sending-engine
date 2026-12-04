/** Bot verdicts (PR #38, BOT5). One job: the owner's Confirm Bot / Mark as Human / Approve Referred Contact, remembered by fingerprint. */
import type { Actor } from "../auth/actor";
import type { Tx } from "../db/tx";
import type { Outcome } from "./outcome";

const rule = (c: Tx, a: Actor, fp: string | null, verdict: "BOT" | "HUMAN") =>
  fp ? c.query("INSERT INTO bot_feedback_rules (tenant_id, fingerprint, verdict) VALUES ($1, $2, $3) ON CONFLICT (tenant_id, fingerprint) DO UPDATE SET verdict = EXCLUDED.verdict, hits = bot_feedback_rules.hits + 1, updated_at_utc = now()", [a.tenant, fp, verdict]) : Promise.resolve();

/** Confirm Bot: out of the human inbox and into Automated / Bots; the same mail shape is a bot next time. */
export async function confirmBot(c: Tx, a: Actor, id: number): Promise<Outcome> {
  const r = await c.query("UPDATE approval_queue SET intent_class = 'BOT', bot_override = 'BOT', bot_probability = greatest(coalesce(bot_probability, 0), 95), status = CASE WHEN status = 'PENDING' THEN 'INFO' ELSE status END, read_at_utc = coalesce(read_at_utc, now()) WHERE id = $1 RETURNING bot_fingerprint", [id]);
  if (!r.rowCount) return { code: "NOT_FOUND" };
  await rule(c, a, r.rows[0].bot_fingerprint, "BOT");
  return { code: "BOT_CONFIRMED" };
}

/** Mark as Human: back to Needs Review at 0%, and the same mail shape is never called a bot again. */
export async function markHuman(c: Tx, a: Actor, id: number): Promise<Outcome> {
  const r = await c.query("UPDATE approval_queue SET intent_class = 'UNCERTAIN', bot_override = 'HUMAN', bot_probability = 0, bot_type = 'NONE', status = 'PENDING' WHERE id = $1 RETURNING bot_fingerprint", [id]);
  if (!r.rowCount) return { code: "NOT_FOUND" };
  await rule(c, a, r.rows[0].bot_fingerprint, "HUMAN");
  return { code: "MARKED_HUMAN" };
}

/** Approve Referred Contact: the person the job-change bot points to becomes ONE new lead (no duplicate). */
export async function approveReferred(c: Tx, a: Actor, id: number): Promise<Outcome> {
  const r = (await c.query("SELECT bot_referral->>'email' AS email FROM approval_queue WHERE id = $1 AND bot_type = 'BOT_JOB_CHANGE_REFERRAL'", [id])).rows[0];
  if (!r?.email) return { code: "NO_REFERRAL" };
  const made = await c.query("INSERT INTO leads (tenant_id, email_lower, company_domain, source_platform, status, lead_score) VALUES ($1, $2, split_part($2, '@', 2), 'REFERRAL', 'NEW', 80) ON CONFLICT (tenant_id, email_lower) DO NOTHING RETURNING id", [a.tenant, r.email]);
  await c.query("UPDATE approval_queue SET bot_referral = NULL, archived_at_utc = now() WHERE id = $1", [id]);
  return { code: made.rowCount ? "REFERRAL_APPROVED" : "ALREADY_A_LEAD" };
}
