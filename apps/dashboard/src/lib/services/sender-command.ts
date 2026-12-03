/** Sender status + cap (PR #18). One job: check, clamp to the provider ceiling, then queue ONE SET_SENDER command. */
import { randomUUID } from "node:crypto";
import type { Actor } from "../auth/actor";
import { clampDailyLimit } from "../limits";
import { enqueue } from "./commands";
import { runMutation, type Outcome } from "./outcome";

export const SENDER_STATUSES = ["INCUBATION", "WARMUP", "ACTIVE", "STANDBY"] as const;

/** The audit row holds the sender id and the result only. The worker clamps again and writes the old -> new audit line. */
export function queueSenderChange(actor: Actor, senderId: number, status: string | null, cap: number | null): Promise<Outcome> {
  return runMutation(actor, "SET_SENDER", String(senderId), async (c) => {
    if (status !== null && !(SENDER_STATUSES as readonly string[]).includes(status)) return { code: "BAD_STATUS" };
    if (cap !== null && !(Number.isInteger(cap) && cap >= 0)) return { code: "BAD_CAP" };
    if (status === null && cap === null) return { code: "NO_CHANGE" };
    const row = await c.query("SELECT provider, status FROM sender_accounts WHERE id = $1", [senderId]);
    if (!row.rows.length) return { code: "NOT_FOUND" };
    if (["AUTH_PAUSED", "THROTTLE_COOLDOWN", "AUTO_PAUSED"].includes(row.rows[0].status)) return { code: "ENGINE_OWNED" };
    const clamped = cap === null ? null : clampDailyLimit(row.rows[0].provider, cap);
    const code = await enqueue(c, actor, "SET_SENDER", randomUUID(), { sender_id: senderId, status, cap: clamped, actor: actor.email });
    return { code, meta: { to_status: status, to_cap: clamped } };
  });
}
