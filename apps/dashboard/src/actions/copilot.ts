"use server";
/** Copilot feedback (PR #33). One job: save a thumbs up or down (rating and provider only, never the question or the answer). */
import { guarded } from "../lib/auth/current";
import { runMutation } from "../lib/services/outcome";

export async function rateCopilot(rating: number, provider: string) {
  const r = rating > 0 ? 1 : -1;
  return guarded((a) => runMutation(a, "COPILOT_FEEDBACK", null, async () => ({ code: "RATED", meta: { rating: r, provider: String(provider).replace(/[^a-z0-9:.-]/gi, "").slice(0, 30) } })));
}
