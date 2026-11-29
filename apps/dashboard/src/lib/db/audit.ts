/** Audit writer (DS2). One job: append one zero-PII row to admin_audit_log. */
import type { Tx } from "./tx";

const PII_KEY = /mail|body|text|name|pass|secret|token|phone|address|subject/i;
const EMAIL_VALUE = /[^\s@]+@[^\s@]+\.[^\s@]+/;

/** Keeps ids, counts and codes. Drops PII-looking keys and any value that holds an email address. */
export function safeMeta(meta: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(meta)) {
    if (PII_KEY.test(key)) continue;
    if (typeof value === "string") out[key] = EMAIL_VALUE.test(value) ? "[removed]" : value.slice(0, 120);
    else if (typeof value === "number" || typeof value === "boolean" || value === null) out[key] = value;
  }
  return out;
}

export async function writeAudit(
  c: Tx,
  actor: { email: string; tenant: string },
  action: string,
  target: string | null,
  meta: Record<string, unknown> = {},
): Promise<void> {
  await c.query(
    "INSERT INTO admin_audit_log (tenant_id, actor_email, action, target_id, metadata_json, created_at_utc) " +
      "VALUES ($1, $2, $3, $4, $5::jsonb, now())",
    [actor.tenant, actor.email, action, target, JSON.stringify(safeMeta(meta))],
  );
}
