import { nextRun } from "./cron";

/** Mailbox health (PR #26). One job: the 0-100 score, the tier badge, the stage text and the graduation meter. */
export type Health = {
  status: string; warmupDay: number; checks: number; spanDays: number; inboxPct: number | null;
  bouncePct: number; spamPct: number | null;
};
export type Tier = "Top Performer" | "Healthy" | "Watchlist" | "Going to Spam / Auto-Paused";

export const GATE = { checks: 10, days: 14, inbox: 95 } as const;

/** Inbox placement 40 + 14-day bounce 25 + auth 15 + warm-up maturity 20. No placement data scores 0 for inbox. */
export function healthScore(h: Health): number {
  const inbox = h.checks > 0 && h.inboxPct !== null ? (40 * h.inboxPct) / 100 : 0;
  const bounce = 25 * (1 - Math.min(h.bouncePct / 2, 1));
  const auth = ["AUTH_PAUSED", "THROTTLE_COOLDOWN"].includes(h.status) ? 0 : 15;
  const maturity = h.status === "ACTIVE" ? 20 : 20 * Math.min(h.warmupDay / GATE.days, 1);
  return Math.round(inbox + bounce + auth + maturity);
}

export function tierOf(h: Health): Tier {
  if (["AUTO_PAUSED", "AUTH_PAUSED"].includes(h.status) || (h.spamPct !== null && h.spamPct > 0.1 && h.checks >= 5)) return "Going to Spam / Auto-Paused";
  const s = healthScore(h);
  return s >= 85 ? "Top Performer" : s >= 70 ? "Healthy" : "Watchlist";
}

export const tierTone = (t: Tier): "ok" | "warn" | "fail" | "mute" =>
  t === "Top Performer" || t === "Healthy" ? "ok" : t === "Watchlist" ? "warn" : "fail";

/** Same rule as engine/graduation.py: 14 warm-up days, 10 live checks over 14 days, 95% in the Primary inbox. */
export function graduation(h: Health) {
  const reasons: string[] = [];
  if (h.warmupDay < GATE.days) reasons.push(`${GATE.days - h.warmupDay} more warm-up day(s) needed`);
  if (h.checks < GATE.checks) reasons.push(`${GATE.checks - h.checks} more live placement check(s) needed`);
  if (h.spanDays < GATE.days) reasons.push(`checks must span ${GATE.days} days (now ${h.spanDays.toFixed(1)})`);
  if (h.checks > 0 && (h.inboxPct ?? 0) < GATE.inbox) reasons.push(`inbox rate ${(h.inboxPct ?? 0).toFixed(0)}% is below ${GATE.inbox}%`);
  if (h.checks === 0) reasons.push("no placement data yet, so it stays in WARMUP");
  return { passed: reasons.length === 0, reasons };
}

export function stageText(h: Health): string {
  if (h.status === "WARMUP") return graduation(h).passed ? "READY" : `WARMUP Day ${h.warmupDay}/${GATE.days}`;
  return h.status;
}

/** Peer mails per day while warming (engine/warmup.py daily_volume). */
/** PR #38 (WU2) ramp bands, shown as a range: days 1-3 -> 4-6, 4-7 -> 8-12, 8-11 -> 14-18, 12+ -> 20-25. */
export const rampToday = (day: number) => (day <= 3 ? "4-6" : day <= 7 ? "8-12" : day <= 11 ? "14-18" : "20-25");

/** The next warm-up round: the 30-minute run after midnight UTC once today's round is done, else the next run. */
export function nextWarmup(status: string, last: string | null, now = new Date()): Date | null {
  if (!["INCUBATION", "WARMUP", "ACTIVE"].includes(status)) return null;
  const doneToday = last === now.toISOString().slice(0, 10);
  const from = doneToday ? new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + 1)) : now;
  return nextRun("*/30 * * * *", new Date(from.getTime() - (doneToday ? 60_000 : 0)));
}

type Dns = { name: string; status: string }[];
