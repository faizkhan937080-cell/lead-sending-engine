/** Instant mailbox remove (PR #32). One job: archive one mailbox right now, inside the dashboard's own database transaction (no worker wait).
 * Password overwritten with the fixed dead token, cap 0, pinned leads released, pending warm-up replies cancelled. History rows stay (foreign keys intact). */
import type { Actor } from "../auth/actor";
import { runMutation, type Outcome } from "./outcome";

export const DEAD_TOKEN = "gAAAAA-removed-mailbox";

/** True remove: a mailbox with no history is hard-deleted (no ghost row). One that has history keeps its row (foreign keys), archived. */
export function removeSenderNow(actor: Actor, senderId: number): Promise<Outcome> {
  return runMutation(actor, "REMOVE_SENDER", String(senderId), async (c) => {
    const row = await c.query("SELECT status FROM sender_accounts WHERE id = $1 FOR UPDATE", [senderId]);
    if (!row.rows.length) return { code: "NOT_FOUND" };
    if (row.rows[0].status === "REMOVED") return { code: "ALREADY_REMOVED" };
    await c.query("UPDATE leads SET sticky_sender_id = NULL WHERE sticky_sender_id = $1", [senderId]);
    const q = await c.query("DELETE FROM warmup_reply_queue WHERE replier_sender_id = $1 AND sent_at_utc IS NULL", [senderId]);
    const meta = { from_status: row.rows[0].status, cancelled_replies: q.rowCount ?? 0 };
    await c.query("SAVEPOINT hard_delete");
    try {
      await c.query("DELETE FROM sender_accounts WHERE id = $1", [senderId]);
      return { code: "SENDER_REMOVED", meta: { ...meta, to_status: "DELETED" } };
    } catch {
      await c.query("ROLLBACK TO SAVEPOINT hard_delete");   // history rows point at it: archive instead
    }
    await c.query("UPDATE sender_accounts SET status = 'REMOVED', paused_from = NULL, daily_limit = 0, sender_credentials_enc = $2, updated_at = now() WHERE id = $1", [senderId, DEAD_TOKEN]);
    return { code: "SENDER_REMOVED", meta: { ...meta, to_status: "REMOVED" } };
  });
}
