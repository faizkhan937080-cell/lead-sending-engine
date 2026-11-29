/** Add New Sender flow (SD4, DS3). One job: check first, then encrypt and save, then audit. Shared by the modal and the API. */
import type { Actor } from "../auth/actor";
import { writeAudit } from "../db/audit";
import { withTenant } from "../db/tx";
import { runMutation, type Outcome } from "./outcome";
import { insertSender, preCheck, type NewSender } from "./senders";

export function normalise(input: NewSender): NewSender {
  return { ...input, email: input.email.trim().toLowerCase(), password: input.password.replace(/\s+/g, "") };
}

export async function addSenderFlow(actor: Actor, input: NewSender, check = preCheck): Promise<Outcome> {
  const s = normalise(input);
  const failed = await check(s);                         // network only: no database session is open here
  if (failed) {
    await withTenant(actor.tenant, (c) => writeAudit(c, actor, "ADD_SENDER", null, { result: failed }));
    return { code: failed };
  }
  return runMutation(actor, "ADD_SENDER", null, (c) => insertSender(c, actor.tenant, s));
}
