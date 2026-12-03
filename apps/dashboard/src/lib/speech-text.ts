/** Speech text (PR #36). One job: turn a chat reply into clean, natural spoken text and sentence-sized chunks. */
export const hasDevanagari = (t: string): boolean => /[ऀ-ॿ]/.test(t);

export function sanitizeForSpeech(text: string): string {
  return String(text ?? "")
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/https?:\/\/\S+|www\.\S+/gi, " ")
    .replace(/`([^`]*)`/g, "$1")
    .replace(/^\s{0,3}#{1,6}\s*/gm, "")
    .replace(/^\s*(?:[-*•]|\d+[.)])\s+/gm, "")
    .replace(/[*_~>|]+/g, (m) => (m.includes("_") && m.length === 1 ? " " : ""))
    .replace(/\[|\]|\{|\}/g, " ")
    .replace(/(\d+)\s*\/\s*(\d+)/g, "$1 of $2")
    .replace(/(^|\s)\/([a-z][\w-]*)/gi, "$1$2 page")
    .replace(/(\d+(?:\.\d+)?)\s*%/g, "$1 percent")
    .replace(/\bDRY_RUN\b/g, "dry run").replace(/\bAPPROVAL_MODE\b/g, "approval mode")
    .replace(/\bSMTP\b/g, "S M T P").replace(/\bIMAP\b/g, "I M A P").replace(/\bUTC\b/g, "U T C")
    .replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/gu, " ")
    .replace(/\s*\n+\s*/g, ". ").replace(/\.\s*\./g, ".").replace(/\s+/g, " ").trim();
}

/** Chrome cuts long utterances: keep each chunk under `max` characters, split on sentence ends. */
export function chunkSentences(text: string, max = 180): string[] {
  const out: string[] = [];
  let cur = "";
  for (const s of text.match(/[^.!?।]+[.!?।]?/g) ?? []) {
    if ((cur + s).length > max && cur) { out.push(cur.trim()); cur = ""; }
    if (s.length > max) { for (let i = 0; i < s.length; i += max) out.push(s.slice(i, i + max).trim()); } else cur += s;
  }
  if (cur.trim()) out.push(cur.trim());
  return out.filter(Boolean);
}
