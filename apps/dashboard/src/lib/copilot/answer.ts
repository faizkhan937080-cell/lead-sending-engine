/** Copilot answer (PR #33). One job: scrub the chat, add the live snapshot, ask the free providers, else the built-in summary. Read-only: no tool, no write, no send. */
import { isHinglish, summary } from "./fallback";
import { ask, providerStatus, type Msg } from "./providers";
import { hasPii, scrub } from "./scrub";
import type { Snapshot } from "./snapshot";

export const SYSTEM = (snapshot: Snapshot, hinglish: boolean) => [
  "You are the read-only system assistant of a cold-email sending dashboard. Answer ONLY from the JSON snapshot below. If the answer is not in it, say you do not know.",
  "You cannot change anything, send mail, or see lead emails or reply text. Never ask for or repeat emails, passwords or links.",
  hinglish ? "The user writes Hindi/Hinglish: answer in short, simple Hinglish (Roman script)." : "Answer in short, plain English.",
  "Be brief: at most 6 short lines. Use mailbox names exactly as in the snapshot.",
  `SNAPSHOT: ${JSON.stringify(snapshot)}`,
].join("\n");

export function clean(raw: unknown): Msg[] {
  const list = Array.isArray(raw) ? raw : [];
  return list.slice(-10).map((m: any) => ({ role: m?.role === "assistant" ? "assistant" : "user", content: scrub(String(m?.content ?? "")).slice(0, 1000) } as Msg)).filter((m) => m.content.trim());
}

export async function answer(snapshot: Snapshot, raw: unknown, env: Record<string, string | undefined> = process.env, doFetch: typeof fetch = fetch) {
  const msgs = clean(raw);
  if (!msgs.length || msgs[msgs.length - 1].role !== "user") return { reply: "", provider: "none", ai: false, status: providerStatus(env) };
  const hi = isHinglish(msgs[msgs.length - 1].content);
  const system = SYSTEM(snapshot, hi);
  if (hasPii(system) || msgs.some((m) => hasPii(m.content))) return { reply: summary(snapshot, hi), provider: "built-in", ai: false, status: providerStatus(env) };   // last gate
  const r = await ask(system, msgs, env, doFetch);
  return r ? { reply: r.text, provider: r.provider, ai: true, status: providerStatus(env) } : { reply: summary(snapshot, hi), provider: "built-in", ai: false, status: providerStatus(env) };
}
