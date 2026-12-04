/** Inbox mailbox bar data (PR #39, RB2). One job: every mailbox with its unread human replies and its AI / Manual state. */
import { withTenant } from "../db/tx";
import { readToggles, type Mode } from "../services/ai-reply";

export type MailboxTab = { id: number; email: string; unread: number; ai: Mode };

export async function loadMailboxBar(tenant: string): Promise<{ boxes: MailboxTab[]; global: Mode; unreadAll: number }> {
  return withTenant(tenant, async (c) => {
    const rows = (await c.query("SELECT s.id, s.email, count(a.id) FILTER (WHERE a.read_at_utc IS NULL AND a.archived_at_utc IS NULL AND a.intent_class <> 'BOT')::int AS unread FROM sender_accounts s LEFT JOIN approval_queue a ON a.sender_id = s.id WHERE s.status <> 'REMOVED' GROUP BY s.id, s.email ORDER BY s.email LIMIT 40")).rows;
    const t = await readToggles(c);
    return { global: t.global, unreadAll: rows.reduce((n, r) => n + r.unread, 0), boxes: rows.map((r) => ({ id: Number(r.id), email: r.email, unread: r.unread, ai: (t.mailbox[String(r.id)] ?? "MANUAL") as Mode })) };
  }, true);
}
