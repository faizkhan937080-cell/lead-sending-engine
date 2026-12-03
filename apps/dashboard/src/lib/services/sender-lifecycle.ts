/** Mailbox lifecycle (PR #29). One job: validate, then queue ONE SET_SENDER command with an action (PAUSE, RESUME, REMOVE). */
import { randomUUID } from "node:crypto";
import type { Actor } from "../auth/actor";
import { enqueue } from "./commands";
import { runMutation, type Outcome } from "./outcome";

export const ACTIONS = ["PAUSE", "RESUME", "REMOVE"] as const;
const AUDIT = { PAUSE: "PAUSE_SENDER", RESUME: "RESUME_SENDER", REMOVE: "REMOVE_SENDER" } as const;
type Action = (typeof ACTIONS)[number];

/** The worker does the change and the audit line; this one only records that the request was queued. */
export function queueSenderAction(actor: Actor, senderId: number, action: string): Promise<Outcome> {
  if (!(ACTIONS as readonly string[]).includes(action)) return Promise.resolve({ code: "BAD_ACTION" });
  return runMutation(actor, AUDIT[action as Action], String(senderId), async (c) => {
    const row = await c.query("SELECT status FROM sender_accounts WHERE id = $1", [senderId]);
    if (!row.rows.length) return { code: "NOT_FOUND" };
    const code = await enqueue(c, actor, "SET_SENDER", randomUUID(), { sender_id: senderId, action, actor: actor.email });
    return { code, meta: { action } };
  });
}
