"use server";
/** Records actions (PR #14). One job: Add to Suppression (queued for the worker, audited). */
import { revalidatePath } from "next/cache";
import { guarded } from "../lib/auth/current";
import { wakeWorker } from "../lib/services/commands";
import { queueSuppression } from "../lib/services/suppression";

export async function addSuppression(scope: string, value: string) {
  const out = await guarded((a) => queueSuppression(a, String(scope), String(value).slice(0, 320)));
  if (out.code === "QUEUED") await wakeWorker();
  revalidatePath("/records");
  return out;
}
