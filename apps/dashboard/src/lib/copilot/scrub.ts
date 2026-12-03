/** Copilot PII shield (PR #33). One job: nothing that looks like an email, link, secret or long number ever reaches a free AI provider. */
const EMAIL = /[^\s@<>()"',;]+@[^\s@<>()"',;]+\.[A-Za-z]{2,}/g;
const URL_ = /\b(?:https?:\/\/|www\.)\S+/gi;
const SECRET = /\b(?:[A-Za-z0-9_-]{32,}|gAAAAA[\w=-]+|sk-[\w-]{10,}|gsk_[\w-]{10,}|AIza[\w-]{20,})\b/g;
const LONG_NUMBER = /\b\d{9,}\b/g;

export function scrub(text: string): string {
  return String(text ?? "").replace(EMAIL, "[email]").replace(URL_, "[link]").replace(SECRET, "[secret]").replace(LONG_NUMBER, "[number]");
}

/** Mailbox label: only the first word before the first dot or @ ("tanu.itcodlab.com@gmail.com" -> "tanu"). */
export const handleOf = (email: string): string => String(email ?? "").split("@")[0].split(".")[0].toLowerCase().replace(/[^a-z0-9_-]/g, "").slice(0, 24) || "mailbox";

/** True when the text still holds something an AI provider must never see. Used by the route as a last gate and by the tests. */
export const hasPii = (text: string): boolean => /[^\s@]+@[^\s@]+\.[A-Za-z]{2,}|https?:\/\/|gAAAAA|gsk_|AIza/i.test(String(text));
