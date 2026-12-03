/** Copy Studio preview (PR #31). One job: show a template filled with a lead's words, count its words and grade the length. */
import type { Kind } from "./copy-lint";

export type Sample = { first: string; company: string };
export const SAMPLE: Sample = { first: "Jane", company: "Acme" };
const VALUES = (s: Sample): Record<string, string> => ({
  observation: `${s.company}'s site takes about 2.1 seconds to load`,
  why: "I was looking at a few sites in your space",
  offer: "a short list of the three fixes that would speed it up",
  proof: "It only uses what is publicly visible on your site, so there is nothing to set up.",
  ask: "Mind if I send it over?", company: s.company, area: "page speed", cta: "Worth a quick reply?",
});

/** First option of every {a|b} group, placeholders filled. */
export function fill(body: string, s: Sample = SAMPLE): string {
  const v = VALUES(s);
  return String(body).replace(/\{([^{}]*)\}/g, (_m, g: string) => g.split("|")[0]).replace(/%([A-Za-z_]+)%/g, (m, k: string) => v[k] ?? m);
}

/** Whole email as the guard counts it: greeting + middle + sign-off. */
export function preview(kind: Kind, body: string, s: Sample = SAMPLE): string {
  const text = fill(body, s);
  return kind === "email1" || kind === "followup1" || kind === "followup2" ? `Hi ${s.first},\n\n${text}\n\nThanks,\nAlex` : text;
}

export const words = (t: string): number => t.split(/\s+/).filter(Boolean).length;
const L6: Partial<Record<Kind, [number, number]>> = { email1: [50, 75], followup1: [40, 85], followup2: [40, 85] };

/** Target 45-80 words. ok = inside the render-guard limit too; warn = inside 45-80 but the guard would block it. */
export function meter(kind: Kind, n: number): { level: "ok" | "warn" | "fail"; text: string } | null {
  const hard = L6[kind];
  if (!hard) return null;
  const level = n >= hard[0] && n <= hard[1] && n >= 45 && n <= 80 ? "ok" : n >= 45 && n <= 80 ? "warn" : "fail";
  return { level, text: `${n} words. Target 45-80, guard limit ${hard[0]}-${hard[1]}.` };
}
