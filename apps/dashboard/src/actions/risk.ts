"use server";
/** Risk Shield actions (PR #42). One job: Acknowledge (audited) and Re-run Health Check (starts the risk_sentinel workflow). */
import { revalidatePath } from "next/cache";
import { guarded } from "../lib/auth/current";
import { dispatchWorkflow } from "../lib/services/commands";
import { runMutation } from "../lib/services/outcome";
import { acknowledge } from "../lib/services/risk";

export async function ackRisk(id: number) {
  const out = await guarded((a) => runMutation(a, "RISK_ACK", String(id), (c) => acknowledge(c, Number(id))));
  revalidatePath("/");
  return out;
}

export async function rerunHealthCheck() {
  const out = await guarded((a) => runMutation(a, "RISK_RERUN", null, async () => ({ code: (await dispatchWorkflow("risk_sentinel.yml")) ? "STARTED" : "NO_DISPATCH_TOKEN" })));
  return out;
}
