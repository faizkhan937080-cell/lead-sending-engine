"use server";
/** Fleet actions (SD3, SD4, DS3). One job: add sender (checked first), lower limit, pause/resume. */
import { revalidatePath } from "next/cache";
import { AuthError } from "../lib/auth/cf-jwt";
import { currentActor, guarded } from "../lib/auth/current";
import { bulkAdd } from "../lib/services/bulk-mailboxes";
import { addSenderFlow } from "../lib/services/add-sender-flow";
import { wakeWorker } from "../lib/services/commands";
import { queueSenderChange } from "../lib/services/sender-command";
import { queueSenderAction } from "../lib/services/sender-lifecycle";
import { removeSenderNow } from "../lib/services/sender-remove";
import { runMutation } from "../lib/services/outcome";
import * as senders from "../lib/services/senders";

export async function addSender(input: senders.NewSender) {
  try {
    const out = await addSenderFlow(await currentActor(true), input);
    revalidatePath("/fleet");
    return out;
  } catch (err) {
    return { code: err instanceof AuthError ? "FORBIDDEN" : "ERROR" };
  }
}

export const setLimit = async (id: number, requested: number) =>
  guarded((a) => runMutation(a, "SET_LIMIT", String(id), (c) => senders.setLimit(c, id, requested))).then((o) => (revalidatePath("/fleet"), o));
export const pauseSender = async (id: number, pause: boolean) =>
  guarded((a) => runMutation(a, pause ? "PAUSE_SENDER" : "RESUME_SENDER", String(id), (c) => senders.pauseResume(c, id, pause))).then((o) => (revalidatePath("/fleet"), o));

export async function changeSender(id: number, status: string | null, cap: number | null) {
  const out = await guarded((a) => queueSenderChange(a, Number(id), status, cap));
  if (out.code === "QUEUED") await wakeWorker();
  revalidatePath("/fleet");
  return out;
}

export async function controlSender(id: number, action: string) {
  const out = await guarded((a) => queueSenderAction(a, Number(id), action));
  if (out.code === "QUEUED") await wakeWorker();
  revalidatePath("/fleet");
  return out;
}

export async function bulkAddMailboxes(text: string) {
  try {
    const results = await bulkAdd(await currentActor(true), String(text ?? ""));
    for (const p of ["/fleet", "/inbox", "/"]) revalidatePath(p);
    return { results };
  } catch (err) {
    return { results: [], code: err instanceof AuthError ? "FORBIDDEN" : "ERROR" };
  }
}

/** PR #32: Remove runs straight in the database (no worker wait); the screen hides the row at once. */
export async function removeMailbox(id: number) {
  const out = await guarded((a) => removeSenderNow(a, Number(id)));
  for (const p of ["/fleet", "/inbox", "/"]) revalidatePath(p);
  return out;
}
