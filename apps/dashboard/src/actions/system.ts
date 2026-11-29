"use server";
/** System actions (SD7, SD8, SD16). One job: kill-switch OFF, Sync Now, workspace switch. */
import { cookies } from "next/headers";
import { revalidatePath } from "next/cache";
import { randomUUID } from "node:crypto";
import { WORKSPACE_COOKIE } from "../lib/auth/actor";
import { AuthError } from "../lib/auth/cf-jwt";
import { COOKIE_OPTIONS } from "../lib/auth/csrf";
import { guarded } from "../lib/auth/current";
import { isProduction, isTenantId } from "../lib/env";
import { enqueue, wakeWorker } from "../lib/services/commands";
import { turnSendingOff } from "../lib/services/killswitch";
import { runMutation } from "../lib/services/outcome";

export async function killSwitch() {
  const out = await guarded((a) => runMutation(a, "KILL_SWITCH_OFF", "GLOBAL_SEND_ENABLED", turnSendingOff));
  revalidatePath("/");
  return out;
}

export async function syncNow() {
  const out = await guarded((a) => runMutation(a, "SYNC_NOW", null, async (c) => ({ code: await enqueue(c, a, "SYNC_NOW", randomUUID()) })));
  if (out.code === "QUEUED") await wakeWorker();
  return out;
}

export async function switchWorkspace(tenant: string) {
  const out = await guarded(async (a) => {
    if (a.role !== "SUPER_ADMIN") throw new AuthError(403, "super admin only");
    if (!isTenantId(tenant)) return { code: "BAD_WORKSPACE" };
    return runMutation(a, "SWITCH_WORKSPACE", tenant, async () => {
      (await cookies()).set(WORKSPACE_COOKIE, tenant, COOKIE_OPTIONS(isProduction()));
      return { code: "SWITCHED" };
    });
  });
  revalidatePath("/", "layout");
  return out;
}
