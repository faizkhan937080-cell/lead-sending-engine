"use server";
/** Fleet actions (SD3, SD4, DS3). One job: add sender (checked first), lower limit, pause/resume. */
import { revalidatePath } from "next/cache";
import { AuthError } from "../lib/auth/cf-jwt";
import { currentActor, guarded } from "../lib/auth/current";
import { addSenderFlow } from "../lib/services/add-sender-flow";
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
