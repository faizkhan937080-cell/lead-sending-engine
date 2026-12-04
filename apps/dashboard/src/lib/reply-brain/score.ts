/** Reply quality score (PR #39, RB5). One job: a deterministic 0-100 score from six weights; the L6 spam check runs offline. */
export type ScoreIn = { body: string; question?: string; pointers?: { label: string; keys: string[] }[]; senderName?: string | null };
export const WEIGHTS = { question: 25, pointers: 20, spam: 20, brevity: 15, cta: 10, signature: 10 } as const;
export type Parts = Record<keyof typeof WEIGHTS, number>;

const SPAMMY = /\b(free|guarantee[d]?|act now|limited time|urgent|winner|100%|risk[- ]free|click here|buy now|cash|earn \$|no obligation)\b/gi;
const stem = (w: string) => (/^(pric|cost|quot|fee|char)/.test(w) ? "cost" : w.slice(0, 4));
const words = (t: string) => (t.toLowerCase().match(/[a-z0-9']{4,}/g) ?? []).map(stem);
export const wordCount = (t: string) => (t.trim() ? t.trim().split(/\s+/).length : 0);

/** L6 spam safety, 0-20: spam words, links, SHOUTING, exclamations and length each cost points. */
export function spamSafety(body: string): number {
  const links = (body.match(/https?:\/\/|www\./gi) ?? []).length;
  const shout = (body.match(/\b[A-Z]{4,}\b/g) ?? []).length;
  const bangs = (body.match(/!/g) ?? []).length;
  const lost = Math.min(12, (body.match(SPAMMY) ?? []).length * 4) + (links > 1 ? 5 : 0) + (shout > 2 ? 4 : 0) + (bangs > 1 ? 3 : 0) + (wordCount(body) > 250 ? 3 : 0);
  return Math.max(0, 20 - lost);
}

export function score({ body, question = "", pointers = [], senderName }: ScoreIn): { total: number; parts: Parts } {
  const b = body.toLowerCase(), n = wordCount(body);
  if (!n) return { total: 0, parts: { question: 0, pointers: 0, spam: 0, brevity: 0, cta: 0, signature: 0 } };
  const have = new Set(words(body)), q = [...new Set(words(question))], hit = q.filter((w) => have.has(w)).length;
  const asked = /\?/.test(question);
  const parts: Parts = {
    question: Math.round(WEIGHTS.question * (q.length ? Math.min(1, (hit / Math.min(q.length, 6)) * (asked ? 1.6 : 2)) : n ? 0.6 : 0)),
    pointers: pointers.length ? Math.round((WEIGHTS.pointers * pointers.filter((p) => p.keys.some((k) => b.includes(k.toLowerCase()))).length) / pointers.length) : 10,
    spam: spamSafety(body),
    brevity: !n ? 0 : n >= 40 && n <= 150 ? 15 : n >= 20 && n <= 220 ? 9 : 4,
    cta: ((c) => (c === 1 ? 10 : c === 2 ? 7 : c === 0 ? 4 : 3))((body.match(/\?/g) ?? []).length),
    signature: senderName && body.trim().split(/\n/).slice(-3).join(" ").toLowerCase().includes(senderName.trim().split(/\s+/)[0].toLowerCase()) ? 10 : /\n\s*(best|thanks|regards|cheers)\b/i.test(body) ? 5 : 0,
  };
  return { total: Math.max(0, Math.min(100, Object.values(parts).reduce((a, v) => a + v, 0))), parts };
}
