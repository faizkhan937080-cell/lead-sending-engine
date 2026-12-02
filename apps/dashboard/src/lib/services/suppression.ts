/** Add to Suppression (PR #14). One job: check, then queue ONE ADD_SUPPRESSION command (the worker writes the rule). */
import { randomUUID } from "node:crypto";
import type { Actor } from "../auth/actor";
import { checkSuppression } from "../freemail";
import { enqueue } from "./commands";
import { runMutation, type Outcome } from "./outcome";

/** The audit row holds the scope and the result code only: never the address or the domain. */
export function queueSuppression(actor: Actor, scope: string, raw: string): Promise<Outcome> {
  const checked = checkSuppression(scope, raw);
  return runMutation(actor, "ADD_SUPPRESSION", null, async (c) => {
    if (!checked.ok) return { code: checked.code, meta: { scope } };
    const code = await enqueue(c, actor, "ADD_SUPPRESSION", randomUUID(), { scope: checked.scope, value: checked.value });
    return { code, meta: { scope: checked.scope } };
  });
}
