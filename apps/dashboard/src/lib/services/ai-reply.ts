/** AI Auto-Reply switches and undo queue (PR #39, RB1, RB4). One job: three-level Manual / AI toggles, and the 2-minute auto-reply queue. */
import type { Actor } from "../auth/actor";
import type { Tx } from "../db/tx";
import type { Outcome } from "./outcome";

export type Level = "GLOBAL" | "MAILBOX" | "THREAD";
export type Mode = "AI_AUTO" | "MANUAL";
export const UNDO_MINUTES = 2;

export async function setMode(c: Tx, a: Actor, level: Level, ref: string, mode: Mode): Promise<Outcome> {
  if (!["GLOBAL", "MAILBOX", "THREAD"].includes(level) || !["AI_AUTO", "MANUAL"].includes(mode)) return { code: "BAD_INPUT" };
  const key = level === "GLOBAL" ? "" : String(Math.trunc(Number(ref)) || "");
  if (level !== "GLOBAL" && !key) return { code: "BAD_INPUT" };
  await c.query("INSERT INTO ai_reply_settings (tenant_id, level, ref, mode) VALUES ($1, $2, $3, $4) ON CONFLICT (tenant_id, level, ref) DO UPDATE SET mode = EXCLUDED.mode, updated_at_utc = now()", [a.tenant, level, key, mode]);
  return { code: mode === "AI_AUTO" ? "AI_AUTO_ON" : "MANUAL_ON", meta: { level, ref: key, mode } };
}

export type Toggles = { global: Mode; mailbox: Record<string, Mode>; thread: Record<string, Mode> };
/** Missing global or mailbox row = Manual. Missing thread row = follows the two above. */
export async function readToggles(c: Tx): Promise<Toggles> {
  const rows = (await c.query("SELECT level, ref, mode FROM ai_reply_settings")).rows as { level: Level; ref: string; mode: Mode }[];
  const t: Toggles = { global: "MANUAL", mailbox: {}, thread: {} };
  for (const r of rows) { if (r.level === "GLOBAL") t.global = r.mode; else t[r.level === "MAILBOX" ? "mailbox" : "thread"][r.ref] = r.mode; }
  return t;
}
export const effective = (t: Toggles, sender: number | null, thread: number): boolean =>
  t.global === "AI_AUTO" && sender !== null && t.mailbox[String(sender)] === "AI_AUTO" && t.thread[String(thread)] !== "MANUAL";

export async function queueAuto(c: Tx, a: Actor, q: { approvalId: number; senderId: number | null; subject: string; body: string; confidence: number; quality: number }): Promise<Outcome & { queueId?: number }> {
  const r = await c.query("INSERT INTO ai_reply_queue (tenant_id, approval_id, sender_id, subject, body, confidence, quality, send_after_utc) VALUES ($1, $2, $3, $4, $5, $6, $7, now() + make_interval(mins => $8)) RETURNING id",
    [a.tenant, q.approvalId, q.senderId, q.subject.slice(0, 200), q.body.slice(0, 2000), q.confidence, q.quality, UNDO_MINUTES]);
  return { code: "AUTO_REPLY_QUEUED", queueId: r.rows[0].id, meta: { approval: q.approvalId, confidence: q.confidence, quality: q.quality } };
}

export async function cancelAuto(c: Tx, id: number): Promise<Outcome> {
  const r = await c.query("UPDATE ai_reply_queue SET status = 'CANCELLED' WHERE id = $1 AND status = 'QUEUED' RETURNING 1", [id]);
  return { code: r.rowCount ? "AUTO_REPLY_CANCELLED" : "TOO_LATE" };
}
