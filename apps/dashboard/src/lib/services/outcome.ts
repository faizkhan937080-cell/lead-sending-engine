/** Result of an action (DS2). One job: a code the screen can show, plus zero-PII audit facts. */
import type { Actor } from "../auth/actor";
import { writeAudit } from "../db/audit";
import { withTenant, type Tx } from "../db/tx";

export type Outcome = { code: string; meta?: Record<string, unknown> };

/** Runs the change and its audit row in ONE transaction: no mutation exists without its audit line. */
export async function runMutation(
  actor: Actor,
  action: string,
  target: string | null,
  fn: (c: Tx) => Promise<Outcome>,
): Promise<Outcome> {
  return withTenant(actor.tenant, async (c) => {
    const out = await fn(c);
    await writeAudit(c, actor, action, target, { result: out.code, ...(out.meta ?? {}) });
    return { code: out.code };
  });
}
