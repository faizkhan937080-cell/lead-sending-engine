/** Copy Studio linter (PR #31, L6). One job: spot spam words, broken placeholders and the word count BEFORE a template is saved.
 * Mirrors copy_engine/render_guard.py and copy_engine/overrides.py (tests/test_copy_studio.py checks the word list is identical). */
export const SPAM_WORDS = [
  "act now", "limited time", "click here", "buy now", "order now", "guarantee", "guaranteed", "risk free",
  "risk-free", "no obligation", "winner", "congratulations", "cash", "earn money", "make money", "extra income",
  "double your", "100%", "urgent", "exclusive deal", "special promotion", "once in a lifetime", "dear friend",
  "lowest price", "best price", "cheap", "discount", "bargain", "credit card", "no credit check", "apply now",
  "call now", "do not delete", "not spam", "increase sales", "increase traffic", "viagra", "lottery", "prize",
  "miracle", "amazing", "incredible", "unbeatable", "instant", "no fees", "no cost", "web traffic",
  "visit our website", "order today", "while supplies last", "save big", "clearance", "hurry", "expires",
  "what are you waiting for", "you have been selected", "bonus", "giveaway", "fantastic", "lowest rate", "free",
  "for free", "free of charge", "quick question", "reply with stop", "reply stop", "just reply stop",
  "reply with the word stop", "100% free",
];
export const PLACEHOLDERS = ["observation", "why", "offer", "proof", "ask", "company", "area", "cta"] as const;
export const KINDS = [
  { kind: "subject", label: "Subject Pool", hint: "One subject line per row. Used for Email 1 when the lead has a company." },
  { kind: "email1", label: "Email 1", hint: "Middle of the first email. Greeting and sign-off are added automatically." },
  { kind: "followup1", label: "Follow-Up 1 (Day 3)", hint: "Middle of the second email. Subject is Re: of Email 1." },
  { kind: "followup2", label: "Follow-Up 2 (Day 7)", hint: "Middle of the third email. Subject is Re: of Email 1." },
  { kind: "footer", label: "Footer / Sign-off", hint: "The opt-out line. The two-line business address is always added under it." },
] as const;
export type Kind = (typeof KINDS)[number]["kind"];
export const isKind = (k: string): k is Kind => KINDS.some((x) => x.kind === k);

const esc = (w: string) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
export const SPAM_RE = new RegExp(`\\b(?:${SPAM_WORDS.map(esc).join("|")})(?!\\w)`, "gi");
const EMOJI = /[\u{1F000}-\u{1FAFF}☀-➿⭐⭕️‍]/u;
const LINK = /https?:\/\/|www\.|<\s*\/?\s*[a-z!][^>]*>|!\[|\[[^\]]*\]\(/i;

export type Lint = { spam: string[]; badPlaceholders: string[]; bracesOk: boolean; other: string[]; ok: boolean };

export function lint(body: string): Lint {
  const text = String(body ?? "");
  const spam = [...new Set((text.match(SPAM_RE) ?? []).map((s) => s.toLowerCase()))];
  const names = [...text.matchAll(/%([A-Za-z_]+)%/g)].map((m) => m[1]);
  const badPlaceholders = [...new Set(names.filter((p) => !(PLACEHOLDERS as readonly string[]).includes(p)))];
  let depth = 0, bracesOk = true;
  for (const ch of text) {
    depth += (ch === "{" ? 1 : 0) - (ch === "}" ? 1 : 0);
    if (depth < 0 || depth > 1) { bracesOk = false; break; }
  }
  if (depth !== 0) bracesOk = false;
  const other: string[] = [];
  if (!text.trim()) other.push("The template is empty.");
  if (text.includes("!")) other.push("Exclamation marks are blocked.");
  if (EMOJI.test(text)) other.push("Emoji are blocked.");
  if (LINK.test(text)) other.push("Links and HTML are blocked.");
  if (text.length > 2000) other.push("Longer than 2000 characters.");
  return { spam, badPlaceholders, bracesOk, other, ok: !spam.length && !badPlaceholders.length && bracesOk && !other.length };
}

/** Plain-words list of everything wrong (empty = safe to save). */
export function issues(l: Lint): string[] {
  return [
    ...l.spam.map((w) => `Spam word: "${w}"`), ...l.badPlaceholders.map((p) => `Unknown placeholder %${p}%`),
    ...(l.bracesOk ? [] : ["Curly braces are broken. Use {one|two} with matching braces."]), ...l.other,
  ];
}
