/** Claude Reply Brain (PR #39, RB3). One job: Anthropic Claude ONLY. No key = pending, never a cheaper model; no other provider is called here. */
export const brainKey = (env: Record<string, string | undefined> = process.env) => env.ANTHROPIC_API_KEY?.trim() || null;
export const brainModel = (env: Record<string, string | undefined> = process.env) => env.CLAUDE_REPLY_MODEL?.trim() || "claude-sonnet-4-5";
export type Brain = { draft: string; confidence: number; intent: string; pointers: { label: string; keys: string[] }[] };
export type BrainOut = { pending: true } | { pending: false; error: string } | { pending: false; error?: undefined; brain: Brain };

const SYSTEM = "You write short, honest B2B email replies for a small agency owner. Use only the facts in the packet. One clear next step, no hype, no links, sign with the sender first name. " +
  'Reply with JSON only: {"draft": string, "confidence": 0-100, "intent": "ROUTINE"|"PRICING"|"LEGAL"|"ANGRY"|"DNC"|"CUSTOM", "pointers": [{"label": string, "keys": [string]}]} with 3 to 5 pointers.';

async function ask(system: string, user: string, env: Record<string, string | undefined>, fetchFn: typeof fetch): Promise<string | null> {
  const key = brainKey(env);
  if (!key) return null;
  const r = await fetchFn("https://api.anthropic.com/v1/messages", {
    method: "POST", headers: { "content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01" },
    body: JSON.stringify({ model: brainModel(env), max_tokens: 900, system, messages: [{ role: "user", content: user }] }),
  });
  if (!r.ok) throw new Error(`claude_${r.status}`);
  const j = (await r.json()) as { content?: { text?: string }[] };
  return j.content?.map((c) => c.text ?? "").join("") ?? "";
}

export function parseBrain(text: string): Brain | null {
  try {
    const j = JSON.parse(text.slice(text.indexOf("{"), text.lastIndexOf("}") + 1));
    if (typeof j.draft !== "string" || !j.draft.trim()) return null;
    const pointers = (Array.isArray(j.pointers) ? j.pointers : []).slice(0, 5).map((p: any) => ({ label: String(p.label ?? "").slice(0, 80), keys: (Array.isArray(p.keys) ? p.keys : []).map(String).slice(0, 4) })).filter((p: { label: string }) => p.label);
    return { draft: j.draft.slice(0, 2000), confidence: Math.max(0, Math.min(100, Math.round(Number(j.confidence) || 0))), intent: String(j.intent ?? "CUSTOM").toUpperCase(), pointers };
  } catch { return null; }
}

export async function draftWithClaude(packet: string, env: Record<string, string | undefined> = process.env, fetchFn: typeof fetch = fetch): Promise<BrainOut> {
  if (!brainKey(env)) return { pending: true };
  try {
    const out = await ask(SYSTEM, packet, env, fetchFn), brain = out ? parseBrain(out) : null;
    return brain ? { pending: false, brain } : { pending: false, error: "bad_claude_reply" };
  } catch (e) { return { pending: false, error: e instanceof Error ? e.message : "claude_failed" }; }
}

/** Compile / Polish: Claude rewrites the owner's draft; the caller keeps the old text for Undo. */
export async function polishWithClaude(packet: string, draft: string, env: Record<string, string | undefined> = process.env, fetchFn: typeof fetch = fetch): Promise<{ pending: true } | { pending: false; text?: string; error?: string }> {
  if (!brainKey(env)) return { pending: true };
  try {
    const text = await ask("Polish this email reply: keep the meaning, answer the lead's question, one clear next step, under 150 words, no links. Return only the reply text.", `${packet}\n\nDRAFT TO POLISH:\n${draft}`, env, fetchFn);
    return text?.trim() ? { pending: false, text: text.trim().slice(0, 2000) } : { pending: false, error: "empty" };
  } catch (e) { return { pending: false, error: e instanceof Error ? e.message : "claude_failed" }; }
}

/** Deep Score: Claude's own 0-100 judgement of the draft against the chronology. */
export async function deepScoreWithClaude(packet: string, draft: string, env: Record<string, string | undefined> = process.env, fetchFn: typeof fetch = fetch): Promise<{ pending: true } | { pending: false; score?: number; error?: string }> {
  if (!brainKey(env)) return { pending: true };
  try {
    const text = await ask('Rate this reply 0-100 for answering the lead, clarity and honesty. Reply with JSON only: {"score": number}', `${packet}\n\nREPLY:\n${draft}`, env, fetchFn);
    const n = Number(JSON.parse((text ?? "").slice((text ?? "").indexOf("{"), (text ?? "").lastIndexOf("}") + 1)).score);
    return Number.isFinite(n) ? { pending: false, score: Math.max(0, Math.min(100, Math.round(n))) } : { pending: false, error: "bad_score" };
  } catch (e) { return { pending: false, error: e instanceof Error ? e.message : "claude_failed" }; }
}
