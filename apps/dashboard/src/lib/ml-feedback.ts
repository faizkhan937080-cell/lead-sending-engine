/** ML human feedback capture (PR #34). One job: store an anonymized feedback row; it NEVER throws or blocks the action. */
import type { Actor } from "./auth/actor";
import { withTenant } from "./db/tx";

export const ML_SOURCES = ["INBOX_REPLY", "COPY_EDIT", "COPILOT_QA"] as const;
export type MlFeedback = { source: (typeof ML_SOURCES)[number]; category?: string; action?: string; template?: string; edited?: boolean; rating?: number; meta?: Record<string, unknown> };

const token = (v: unknown, max = 40): string | null => {
  const s = String(v ?? "").replace(/[^a-z0-9_:.-]/gi, "").slice(0, max);
  return s || null;
};

/** Only short tokens, numbers and booleans survive. Free text, emails and urls can never reach the table. */
export function scrubMeta(meta: Record<string, unknown> = {}): Record<string, string | number | boolean> {
  const out: Record<string, string | number | boolean> = {};
  for (const [k, v] of Object.entries(meta).slice(0, 12)) {
    const key = token(k, 30);
    if (!key || /mail|pass|token|secret|url|body|name|phone/i.test(key)) continue;
    if (typeof v === "number" && Number.isFinite(v)) out[key] = v;
    else if (typeof v === "boolean") out[key] = v;
    else if (typeof v === "string" && !/[@\s/]/.test(v)) { const t = token(v); if (t) out[key] = t; }
  }
  return out;
}

export async function recordFeedback(actor: Actor, f: MlFeedback): Promise<void> {
  try {
    if (!(ML_SOURCES as readonly string[]).includes(f.source)) return;
    const rating = f.rating === undefined || f.rating === 0 ? null : f.rating > 0 ? 1 : -1;
    await withTenant(actor.tenant, (c) => c.query(
      `INSERT INTO ml_human_feedback (tenant_id, schema_version, source, context_category, action_taken, template_used, was_edited, rating, metadata_json)
       VALUES ($1, 1, $2, $3, $4, $5, $6, $7, $8::jsonb)`,
      [actor.tenant, f.source, token(f.category), token(f.action), token(f.template), Boolean(f.edited), rating, JSON.stringify(scrubMeta(f.meta))]));
  } catch { /* ML capture must never fail the real action */ }
}
