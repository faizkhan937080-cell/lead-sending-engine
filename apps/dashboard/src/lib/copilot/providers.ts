/** Copilot providers (PR #33, #35). One job: Gemini first when its key is set (GEMINI_MODEL, default 2.5-flash, then 2.0-flash), else Groq gpt-oss-120b then 20b, else null (built-in summary). Keys come from the environment, are never logged or returned. */
export type Msg = { role: "user" | "assistant"; content: string };
export type Reply = { text: string; provider: string } | null;
type Env = Record<string, string | undefined>;
const TIMEOUT = 20_000;

async function groq(model: string, system: string, msgs: Msg[], key: string, doFetch: typeof fetch): Promise<Reply | "RATE"> {
  const res = await doFetch("https://api.groq.com/openai/v1/chat/completions", {
    method: "POST", signal: AbortSignal.timeout(TIMEOUT), headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
    body: JSON.stringify({ model, temperature: 0.3, max_tokens: 700, messages: [{ role: "system", content: system }, ...msgs] }),
  });
  if (res.status === 429 || res.status >= 500) return "RATE";
  if (!res.ok) return null;
  const text = ((await res.json()) as any)?.choices?.[0]?.message?.content;
  return typeof text === "string" && text.trim() ? { text: text.trim(), provider: `groq:${model.split("/")[1]}` } : null;
}

async function gemini(model: string, system: string, msgs: Msg[], key: string, doFetch: typeof fetch): Promise<Reply> {
  const res = await doFetch(`https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`, {
    method: "POST", signal: AbortSignal.timeout(TIMEOUT), headers: { "x-goog-api-key": key, "Content-Type": "application/json" },
    body: JSON.stringify({ systemInstruction: { parts: [{ text: system }] }, generationConfig: { temperature: 0.3, maxOutputTokens: 700 },
      contents: msgs.map((m) => ({ role: m.role === "assistant" ? "model" : "user", parts: [{ text: m.content }] })) }),
  });
  if (!res.ok) return null;
  const text = ((await res.json()) as any)?.candidates?.[0]?.content?.parts?.map((p: any) => p.text).join("");
  return typeof text === "string" && text.trim() ? { text: text.trim(), provider: `gemini:${model.replace(/^gemini-/, "")}` } : null;
}

/** First provider that answers wins; null means "use the built-in summary". Never throws. */
export async function ask(system: string, msgs: Msg[], env: Env = process.env, doFetch: typeof fetch = fetch): Promise<Reply> {
  const g = (env.GROQ_API_KEY ?? "").trim(), k = (env.GEMINI_API_KEY ?? "").trim();
  const pick = (env.GEMINI_MODEL ?? "").trim().replace(/[^a-z0-9.-]/gi, "");
  if (k) {
    for (const model of [...new Set([pick || "gemini-2.5-flash", "gemini-2.0-flash"])]) {
      try { const r = await gemini(model, system, msgs, k, doFetch); if (r) return r; } catch { /* try the next model */ }
    }
  }
  if (g) {
    for (const model of ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]) {
      try { const r = await groq(model, system, msgs, g, doFetch); if (r && r !== "RATE") return r; if (r === null) break; } catch { /* try the next one */ }
    }
  }
  return null;
}

export const providerStatus = (env: Env = process.env) => ({ groq: Boolean((env.GROQ_API_KEY ?? "").trim()), gemini: Boolean((env.GEMINI_API_KEY ?? "").trim()) });
