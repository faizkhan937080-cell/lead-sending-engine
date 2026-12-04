"use server";
/** Inbox actions (SD2, SD9, SD12, SD21). One job: thin server actions; the rules live in lib/services. */
import { revalidatePath } from "next/cache";
import { currentActor, guarded } from "../lib/auth/current";
import { loadTimeline } from "../lib/queries/inbox";
import { recordFeedback } from "../lib/ml-feedback";
import { wakeWorker } from "../lib/services/commands";
import * as inbox from "../lib/services/inbox";
import * as bots from "../lib/services/bots";
import * as people from "../lib/services/inbox-people";
import { runMutation } from "../lib/services/outcome";

const done = async <T extends { code: string }>(out: T, wake = false): Promise<T> => {
  if (wake && ["QUEUED", "DNC_MARKED", "ERASURE_QUEUED"].includes(out.code)) await wakeWorker();
  revalidatePath("/inbox");
  return out;
};

export const approveAndSend = async (id: number, msgId: string) =>
  done(await guarded((a) => runMutation(a, "APPROVE_SEND", String(id), (c) => inbox.approveSend(c, a, id, msgId))), true);
export const sendHumanReply = async (id: number, draft: inbox.ReplyDraft, info?: { template?: string; edited?: boolean }) => {
  const out = await guarded(async (a) => {
    const o = await runMutation(a, "SEND_REPLY", String(id), (c) => inbox.sendReply(c, a, id, draft));
    await recordFeedback(a, { source: "INBOX_REPLY", action: "sent", template: info?.template, edited: info?.edited, meta: { code: o.code } });
    return o;
  });
  const woke = out.code === "QUEUED" ? await wakeWorker() : false;       // minutes, not the 15-minute schedule, when the token exists
  revalidatePath("/inbox");
  return { code: out.code, woke };
};
export const readItem = async (id: number) => guarded((a) => runMutation(a, "MARK_READ", String(id), (c) => inbox.markRead(c, id)));
export const tagItems = async (list: number[], tag: string) =>
  done(await guarded((a) => runMutation(a, "TAG_ITEMS", null, (c) => inbox.tagItems(c, list, tag))));
export const archiveItems = async (list: number[]) =>
  done(await guarded((a) => runMutation(a, "ARCHIVE_ITEMS", null, (c) => inbox.archiveItems(c, list))));
export const snooze = async (id: number, days: number) =>
  done(await guarded((a) => runMutation(a, "SNOOZE", String(id), (c) => inbox.snoozeItem(c, id, days))));
export const markDnc = async (id: number) =>
  done(await guarded((a) => runMutation(a, "MARK_DNC", String(id), (c) => people.markDnc(c, a, id))), true);
export const markDncMany = async (list: number[]) => {
  for (const id of list.slice(0, 50)) await markDnc(id);
  return { code: "DNC_MARKED" };
};
export const adoptReferral = async (id: number) =>
  done(await guarded((a) => runMutation(a, "ADOPT_REFERRAL", String(id), (c) => people.adoptReferral(c, a, id))));
export const confirmBot = async (id: number) => {
  const out = await guarded(async (a) => { const o = await runMutation(a, "CONFIRM_BOT", String(id), (c) => bots.confirmBot(c, a, id)); await recordFeedback(a, { source: "INBOX_REPLY", category: "bot", action: "bot_confirm" }); return o; });
  return done(out);
};
export const markHuman = async (id: number) => {
  const out = await guarded(async (a) => { const o = await runMutation(a, "MARK_HUMAN", String(id), (c) => bots.markHuman(c, a, id)); await recordFeedback(a, { source: "INBOX_REPLY", category: "bot", action: "bot_human" }); return o; });
  return done(out);
};
export const approveReferred = async (id: number) =>
  done(await guarded((a) => runMutation(a, "APPROVE_REFERRED", String(id), (c) => bots.approveReferred(c, a, id))));
export const subsequence = async (id: number, kind: string, step = 0) =>
  done(await guarded((a) => runMutation(a, "SUBSEQUENCE", String(id), (c) => people.startSubsequence(c, id, kind, step))));

/** Opening the drawer marks the item read (audited) and loads the prospect timeline (SD15). */
export async function openTimeline(id: number) {
  try {
    const actor = await currentActor(true);
    await runMutation(actor, "MARK_READ", String(id), (c) => inbox.markRead(c, id));
    return await loadTimeline(actor.tenant, id);
  } catch {
    return null;
  }
}
export const forgetLead = async (leadId: number) =>
  done(await guarded((a) => runMutation(a, "FORGET_LEAD", String(leadId), (c) => people.forgetLead(c, a, leadId))), true);
