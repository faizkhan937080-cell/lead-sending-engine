/** Auto-reply gate (PR #39, RB4). One job: all FIVE checks must pass before a Claude reply is queued; otherwise it stays an Auto-Draft. */
export type GateIn = { global: boolean; mailbox: boolean; thread: boolean; botPct: number; confidence: number; intent: string; text: string; l6: number; quality: number };
const SENSITIVE = /\b(pric(e|ing)|quote|discount|negotiat\w*|lawyer|legal|sue|lawsuit|contract|angry|furious|complain\w*|scam|spam|unsubscribe|remove me|stop (emailing|mailing)|do not contact|custom|scope|refund)\b/i;
const ROUTINE = new Set(["ROUTINE", "INFO", "SCHEDULING", "POSITIVE", "QUESTION"]);

export const isRoutine = (intent: string, text: string) => ROUTINE.has(intent.toUpperCase()) && !SENSITIVE.test(text);

export function decide(g: GateIn): { queue: boolean; failed: string[] } {
  const failed: string[] = [];
  if (!(g.global && g.mailbox && g.thread)) failed.push("a switch is OFF");
  if (!(g.botPct < 15)) failed.push("bot probability is 15% or more");
  if (!(g.confidence >= 85)) failed.push("Claude confidence is under 85%");
  if (!isRoutine(g.intent, g.text)) failed.push("not a routine intent (pricing, legal, angry, DNC or custom scope)");
  if (!(g.l6 >= 16 && g.quality >= 85)) failed.push("spam check or quality score is under 85%");
  return { queue: !failed.length, failed };
}
