/** Inbox sample preview data (PR #32). One job: demo threads for the Preview Mode menu. Fixed text only: no database, no SMTP, no real people. */
import type { Msg } from "@/components/ThreadView";

export type Sample = { id: string; sender: string; senderName: string; from: string; leadName: string; company: string; to: string; waited: number; band: "green" | "amber" | "red"; bot: number; thread: Msg[] };
export const MODES = [
  { key: "live", label: "Live Inbox (Real Leads)" },
  { key: "yashvi", label: "Sample: Yashvi Mailbox Reply" },
  { key: "joni", label: "Sample: Joni Mailbox Reply" },
  { key: "multi", label: "Sample: Simultaneous Multi-Mailbox (Yashvi + Joni + Tanu)" },
] as const;
export type Mode = (typeof MODES)[number]["key"];
export const isMode = (m: string): m is Mode => MODES.some((x) => x.key === m);

const mk = (sender: string, senderName: string, leadName: string, company: string, waited: number, band: Sample["band"], mins: number, reply: string, bot = 0): Sample => {
  const from = `${sender}@sample.invalid`, to = `${leadName.toLowerCase().replace(/\W/g, "")}@sample-co.invalid`, at = (m: number) => new Date(Date.UTC(2026, 11, 4, 4, 0) - m * 60_000).toISOString();
  const subject = `site speed at ${company}`;
  return { id: sender, sender, senderName, from, leadName, company, to, waited, band, bot,
    thread: [
      { at: at(mins + 2880), from, to, subject, body: `Hi ${leadName},\n\n${company}'s site takes about 2.1 seconds to load. I can put together a short list of the three fixes that would speed it up. Mind if I send it over?\n\nThanks,\n${senderName}`, kind: "US", label: "Email 1" },
      { at: at(mins), from: to, to: from, subject: `Re: ${subject}`, body: reply, kind: "LEAD", label: "Lead reply" },
    ] };
};
export const SAMPLES: Record<string, Sample> = {
  yashvi: mk("yashvi", "Yashvi Shah", "Ravi", "Acme Interiors", 8, "green", 8, "Sounds interesting. Yes, please send the list and tell me what it costs.", 3),
  joni: mk("joni", "Joni Dsouza", "Meera", "Northwind Clinic", 22, "amber", 22, "Not now, but can you call me next week to talk about it?", 0),
  tanu: mk("tanu", "Tanu Verma", "Karan", "Bluebird Travels", 41, "red", 41, "We already work with an agency. What would you do differently?", 62),
};
export const samplesFor = (mode: Mode): Sample[] =>
  mode === "yashvi" ? [SAMPLES.yashvi] : mode === "joni" ? [SAMPLES.joni] : mode === "multi" ? [SAMPLES.yashvi, SAMPLES.joni, SAMPLES.tanu] : [];
