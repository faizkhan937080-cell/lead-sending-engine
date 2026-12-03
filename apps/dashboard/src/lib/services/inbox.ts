/** Inbox actions (SD2, SD11, SD13). One job: approve, tag, archive and snooze reply items. */
import { createHash, randomUUID } from "node:crypto";
import type { Actor } from "../auth/actor";
import type { Tx } from "../db/tx";
import { enqueue } from "./commands";
import type { Outcome } from "./outcome";

export const TAGS = ["HOT", "PRICING", "AUDIT", "FOLLOW_UP", "LATER", "NOT_INTERESTED"] as const;
export const SNOOZE_DAYS = [30, 60, 90] as const;
const MAX_BULK = 50;
const ids = (list: number[]): number[] => [...new Set(list.filter((n) => Number.isInteger(n) && n > 0))].slice(0, MAX_BULK);

/**
 * Approve & Send = validate, then queue. The worker's own UPDATE ... WHERE action_uuid AND status='PENDING'
 * AND latest_msg_id is the real lock (SD2); the Sent-folder check (X22) and kill-switch run there too.
 */
export async function approveSend(c: Tx, actor: Actor, id: number, expectedMsgId: string): Promise<Outcome> {
  const row = await c.query(
    "SELECT action_uuid FROM approval_queue WHERE id = $1 AND status = 'PENDING' AND latest_msg_id = $2",
    [id, expectedMsgId],
  );
  if (!row.rows.length) return { code: "ALREADY_DONE_OR_STALE" };
  const flag = await c.query("SELECT value FROM system_config WHERE key = 'GLOBAL_SEND_ENABLED'");
  if (flag.rows[0]?.value !== "true") return { code: "SENDING_DISABLED" };
  const actionUuid: string = row.rows[0].action_uuid;
  const code = await enqueue(c, actor, "APPROVE_SEND", actionUuid, { action_uuid: actionUuid, expected_msg_id: expectedMsgId });
  await c.query("UPDATE approval_queue SET read_at_utc = coalesce(read_at_utc, now()) WHERE id = $1", [id]);
  return { code, meta: { approval: id } };
}

export async function markRead(c: Tx, id: number): Promise<Outcome> {
  const r = await c.query("UPDATE approval_queue SET read_at_utc = coalesce(read_at_utc, now()) WHERE id = $1 RETURNING 1", [id]);
  return { code: r.rowCount ? "READ" : "NOT_FOUND" };
}

export async function tagItems(c: Tx, list: number[], tag: string): Promise<Outcome> {
  if (!(TAGS as readonly string[]).includes(tag)) return { code: "BAD_TAG" };
  const r = await c.query("UPDATE approval_queue SET tag = $2 WHERE id = ANY($1::bigint[])", [ids(list), tag]);
  return { code: "TAGGED", meta: { count: r.rowCount ?? 0, tag } };
}

export async function archiveItems(c: Tx, list: number[]): Promise<Outcome> {
  const r = await c.query(
    "UPDATE approval_queue SET archived_at_utc = now() WHERE id = ANY($1::bigint[]) AND archived_at_utc IS NULL",
    [ids(list)],
  );
  return { code: "ARCHIVED", meta: { count: r.rowCount ?? 0 } };
}

export async function snoozeItem(c: Tx, id: number, days: number): Promise<Outcome> {
  if (!(SNOOZE_DAYS as readonly number[]).includes(days)) return { code: "BAD_DAYS" };
  const r = await c.query(
    "UPDATE approval_queue SET snoozed_until_utc = now() + make_interval(days => $2) WHERE id = $1 RETURNING 1",
    [id, days],
  );
  return { code: r.rowCount ? "SNOOZED" : "NOT_FOUND", meta: { days } };
}

export const shaOf = (email: string): string => createHash("sha256").update(email.trim().toLowerCase()).digest("hex");

export const MAX_REPLY = 2000;
export type ReplyDraft = { body: string; subject?: string; cc?: string; bcc?: string };
const MAIL = /^[^\s@<>,;"]+@[^\s@<>,;"]+\.[^\s@<>,;"]+$/;
const mails = (raw?: string): string[] | null => {
  const list = (raw ?? "").split(/[,;\s]+/).filter(Boolean);
  return list.length <= 5 && list.every((x) => MAIL.test(x)) ? list : null;
};

/** Human reply: validate, then queue SEND_REPLY. The worker holds the mailbox login, threads the mail and locks the lead. */
export async function sendReply(c: Tx, actor: Actor, id: number, draft: ReplyDraft): Promise<Outcome> {
  const text = draft.body.trim();
  if (!text) return { code: "EMPTY_BODY" };
  if (text.length > MAX_REPLY) return { code: "TOO_LONG" };
  if (mails(draft.cc) === null || mails(draft.bcc) === null) return { code: "BAD_ADDRESS" };
  const row = await c.query("SELECT 1 FROM approval_queue WHERE id = $1 AND lead_id IS NOT NULL AND sender_id IS NOT NULL", [id]);
  if (!row.rows.length) return { code: "NOT_FOUND" };
  const flag = await c.query("SELECT value FROM system_config WHERE key = 'GLOBAL_SEND_ENABLED'");
  if (flag.rows[0]?.value !== "true") return { code: "SENDING_DISABLED" };
  const open = await c.query("SELECT 1 FROM dashboard_commands WHERE command = 'SEND_REPLY' AND status IN ('PENDING', 'RUNNING') AND payload_json->>'approval_id' = $1", [String(id)]);
  if (open.rows.length) return { code: "ALREADY_QUEUED" };
  const code = await enqueue(c, actor, "SEND_REPLY", randomUUID(), {
    approval_id: id, body: text, subject: (draft.subject ?? "").slice(0, 200), cc: draft.cc ?? "", bcc: draft.bcc ?? "",
  });
  await c.query("UPDATE approval_queue SET read_at_utc = coalesce(read_at_utc, now()) WHERE id = $1", [id]);
  return { code, meta: { approval: id } };
}
