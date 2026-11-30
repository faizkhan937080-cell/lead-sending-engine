/** Reply-item people actions (SD9, SD12, SD21, N1). One job: DNC, adopt referral, subsequence, forget. */
import { randomUUID } from "node:crypto";
import type { Actor } from "../auth/actor";
import type { Tx } from "../db/tx";
import { enqueue } from "./commands";
import { shaOf } from "./inbox";
import type { Outcome } from "./outcome";

export const SUBSEQUENCES: Record<string, number[]> = {
  PRICING_CHASE: [3, 7],
  REFERRAL_HANDOFF: [1],
  NURTURE: [30, 60, 90],
};

const item = (c: Tx, id: number) =>
  c.query("SELECT lead_id, lower(from_email) AS email FROM approval_queue WHERE id = $1", [id]).then((r) => r.rows[0]);

/** Mark DNC: suppress now (blocks every send), then queue the immediate reverse-DNC sheet sync. */
export async function markDnc(c: Tx, actor: Actor, id: number): Promise<Outcome> {
  const it = await item(c, id);
  if (!it?.email) return { code: "NOT_FOUND" };
  await c.query(
    "INSERT INTO suppression_list (tenant_id, suppression_tier, scope, email_lower, email_sha256, reason) " +
      "VALUES ($1, 'TENANT_SCOPED', 'EMAIL', $2, $3, 'DASHBOARD_DNC') ON CONFLICT DO NOTHING",
    [actor.tenant, it.email, shaOf(it.email)],
  );
  if (it.lead_id) await c.query("UPDATE leads SET status = 'UNSUBSCRIBED', next_send_at_utc = NULL, updated_at = now() WHERE id = $1", [it.lead_id]);
  await c.query("UPDATE approval_queue SET status = 'SKIPPED_DNC', archived_at_utc = now() WHERE id = $1", [id]);
  await enqueue(c, actor, "REVERSE_DNC", randomUUID());
  return { code: "DNC_MARKED", meta: { approval: id } };
}

/** SD21: the referred person becomes a NEW lead of our own; the referrer stays paused. */
export async function adoptReferral(c: Tx, actor: Actor, id: number): Promise<Outcome> {
  const it = await item(c, id);
  if (!it?.email) return { code: "NOT_FOUND" };
  const made = await c.query(
    "INSERT INTO leads (tenant_id, email_lower, company_domain, source_platform, status, lead_score) " +
      "VALUES ($1, $2, split_part($2, '@', 2), 'REFERRAL', 'NEW', 80) ON CONFLICT (tenant_id, email_lower) DO NOTHING RETURNING id",
    [actor.tenant, it.email],
  );
  await c.query("UPDATE approval_queue SET status = 'SKIPPED_ADOPTED', archived_at_utc = now() WHERE id = $1", [id]);
  return { code: made.rowCount ? "ADOPTED" : "ALREADY_A_LEAD", meta: { approval: id } };
}

/** SD12: record the trigger and its first due date; the lead leaves the live reply queue. */
export async function startSubsequence(c: Tx, id: number, kind: string, step = 0): Promise<Outcome> {
  const days = SUBSEQUENCES[kind]?.[step];
  const it = await item(c, id);
  if (!days || !it?.lead_id) return { code: "BAD_SUBSEQUENCE" };
  await c.query(
    "UPDATE leads SET subsequence = $2, subsequence_step = 0, subsequence_due_utc = now() + make_interval(days => $3), updated_at = now() WHERE id = $1",
    [it.lead_id, kind, days],
  );
  await c.query("UPDATE approval_queue SET status = 'SKIPPED_SUBSEQUENCE', archived_at_utc = now() WHERE id = $1", [id]);
  return { code: "SUBSEQUENCE_STARTED", meta: { kind, days } };
}

/** DPDP/GDPR (N1): stop everything now, queue the erasure (the worker keeps only the address hash). */
export async function forgetLead(c: Tx, actor: Actor, leadId: number): Promise<Outcome> {
  const hit = await c.query("UPDATE leads SET status = 'UNSUBSCRIBED', next_send_at_utc = NULL WHERE id = $1 RETURNING 1", [leadId]);
  if (!hit.rowCount) return { code: "NOT_FOUND" };
  const code = await enqueue(c, actor, "ERASE_LEAD", randomUUID(), { lead_id: leadId });
  return { code: code === "QUEUED" ? "ERASURE_QUEUED" : code, meta: { lead: leadId } };
}
