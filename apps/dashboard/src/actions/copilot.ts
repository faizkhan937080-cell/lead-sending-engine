"use server";
/** Copilot feedback (PR #33). One job: save a thumbs up or down (rating and provider only, never the question or the answer). */
import { guarded } from "../lib/auth/current";
import { recordFeedback } from "../lib/ml-feedback";
import { runMutation } from "../lib/services/outcome";

export async function rateCopilot(rating: number, provider: string) {
  const r = rating > 0 ? 1 : -1;
  return guarded(async (a) => {
    const out = await runMutation(a, "COPILOT_FEEDBACK", null, async () => ({ code: "RATED", meta: { rating: r, provider: String(provider).replace(/[^a-z0-9:.-]/gi, "").slice(0, 30) } }));
    await recordFeedback(a, { source: "COPILOT_QA", action: "thumbs", rating: r, meta: { provider } });
    return out;
  });
}
