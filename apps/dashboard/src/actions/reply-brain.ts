"use server";
/** Reply Brain actions (PR #39). One job: toggles, Claude draft + 5-check gate, polish, deep score, undo. Claude only. */
import { revalidatePath } from "next/cache";
import { currentActor, guarded } from "../lib/auth/current";
import { writeAudit } from "../lib/db/audit";
import { withTenant } from "../lib/db/tx";
import { pushNtfy } from "../lib/ntfy";
import { loadTimeline } from "../lib/queries/inbox";
import { decide } from "../lib/reply-brain/gate";
import { brainKey, deepScoreWithClaude, draftWithClaude, polishWithClaude } from "../lib/reply-brain/claude";
import { formatPacket } from "../lib/reply-brain/packet";
import { score, spamSafety } from "../lib/reply-brain/score";
import * as ai from "../lib/services/ai-reply";
import { runMutation } from "../lib/services/outcome";

export const brainStatus = async () => ({ ready: !!brainKey() });

export const setToggle = async (level: ai.Level, ref: string, mode: ai.Mode) => {
  const out = await guarded((a) => runMutation(a, "AI_REPLY_TOGGLE", `${level}:${ref || "all"}`, (c) => ai.setMode(c, a, level, ref, mode)));
  revalidatePath("/inbox"); revalidatePath("/fleet");
  return out;
};

async function packetFor(tenant: string, id: number) {
  const t = await loadTimeline(tenant, id);
  if (!t.item) return null;
  const packet = formatPacket({ persona: { name: t.item.sender_name, mailbox: t.item.mailbox }, lead: t.lead, thread: t.thread, botPct: t.item.bot_probability ?? 0 });
  const last = [...t.thread].reverse().find((m) => m.kind === "LEAD");
  return { t, packet, question: last?.body ?? "" };
}

/** The no-key fallback: the owner copies this into Claude by hand. */
export async function copyPacket(id: number) {
  try { const p = await packetFor((await currentActor(true)).tenant, id); return p ? { code: "OK", text: p.packet } : { code: "NOT_FOUND", text: "" }; } catch { return { code: "ERROR", text: "" }; }
}

export async function runBrain(id: number) {
  try {
    const actor = await currentActor(true), p = await packetFor(actor.tenant, id);
    if (!p) return { code: "NOT_FOUND" };
    const out = await draftWithClaude(p.packet);
    if (out.pending) return { code: "KEY_PENDING" };
    if (!("brain" in out)) return { code: "BRAIN_ERROR", error: out.error };
    const { brain } = out, q = score({ body: brain.draft, question: p.question, pointers: brain.pointers, senderName: p.t.item.sender_name });
    const sid = await withTenant(actor.tenant, async (c) => (await c.query("SELECT sender_id FROM approval_queue WHERE id = $1", [id])).rows[0]?.sender_id ?? null, true);
    const tg = await withTenant(actor.tenant, (c) => ai.readToggles(c), true);
    const g = decide({ global: tg.global === "AI_AUTO", mailbox: sid !== null && tg.mailbox[String(sid)] === "AI_AUTO", thread: tg.thread[String(id)] !== "MANUAL", botPct: p.t.item.bot_probability ?? 0, confidence: brain.confidence, intent: brain.intent, text: p.question, l6: spamSafety(brain.draft), quality: q.total });
    const base = { code: "AUTO_DRAFT", draft: brain.draft, pointers: brain.pointers, confidence: brain.confidence, quality: q.total, failed: g.failed };
    if (!g.queue) return base;
    const queued = await withTenant(actor.tenant, async (c) => {
      const r = await ai.queueAuto(c, actor, { approvalId: id, senderId: sid, subject: p.t.subject, body: brain.draft, confidence: brain.confidence, quality: q.total });
      await writeAudit(c, actor, "AI_REPLY_QUEUED", String(id), { result: r.code, ...r.meta });
      return r;
    });
    await pushNtfy("Claude Auto-Reply queued", "Claude Auto-Reply queued. Cancel within 2m in the Replies screen.");
    return { ...base, code: "AUTO_REPLY_QUEUED", queueId: queued.queueId };
  } catch { return { code: "ERROR" }; }
}

export async function polish(id: number, draft: string) {
  try { const p = await packetFor((await currentActor(true)).tenant, id); return p ? await polishWithClaude(p.packet, draft.slice(0, 2000)) : { pending: false as const, error: "NOT_FOUND" }; } catch { return { pending: false as const, error: "ERROR" }; }
}
export async function deepScore(id: number, draft: string) {
  try { const p = await packetFor((await currentActor(true)).tenant, id); return p ? await deepScoreWithClaude(p.packet, draft.slice(0, 2000)) : { pending: false as const, error: "NOT_FOUND" }; } catch { return { pending: false as const, error: "ERROR" }; }
}
export const cancelAutoReply = async (queueId: number) => {
  const out = await guarded((a) => runMutation(a, "AI_REPLY_CANCEL", String(queueId), (c) => ai.cancelAuto(c, queueId)));
  revalidatePath("/inbox");
  return out;
};
