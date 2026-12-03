/** Fleet health summary (PR #31). One job: roll the mailbox cards up into stage counts, averages and the next mailbox to graduate. */
import { GATE, graduation, healthScore, stageText, type Health } from "./health";

export type FleetRow = Health & { id: number; email: string; daily_sent_utc: number; cap: number; bouncePct: number };
export const STAGES = ["WARMUP", "READY", "ACTIVE", "PAUSED", "AUTH_PAUSED", "STANDBY"] as const;

const avg = (v: number[]): number | null => (v.length ? Math.round((10 * v.reduce((a, b) => a + b, 0)) / v.length) / 10 : null);

export function summarize(rows: FleetRow[]) {
  const stages: Record<string, number> = Object.fromEntries(STAGES.map((s) => [s, 0]));
  for (const r of rows) {
    const st = stageText(r).startsWith("WARMUP") ? "WARMUP" : stageText(r);
    if (st in stages) stages[st] += 1;
    else if (st === "AUTO_PAUSED") stages.PAUSED += 1;
  }
  const open = rows.filter((r) => r.status === "WARMUP" && !graduation(r).passed);
  const next = [...open].sort((a, b) => b.warmupDay - a.warmupDay)[0] ?? null;
  const live = rows.filter((r) => ["ACTIVE", "WARMUP"].includes(r.status));
  const cap = live.reduce((a, r) => a + r.cap, 0);
  const used = live.reduce((a, r) => a + r.daily_sent_utc, 0);
  return {
    total: rows.length, stages,
    avgHealth: avg(rows.map((r) => healthScore(r))),
    avgInbox: avg(rows.filter((r) => r.inboxPct !== null).map((r) => r.inboxPct as number)),
    avgSpam: avg(rows.filter((r) => r.spamPct !== null).map((r) => r.spamPct as number)),
    avgBounce: avg(rows.map((r) => r.bouncePct)),
    capacityPct: cap ? Math.round((1000 * used) / cap) / 10 : 0, cap, used,
    next: next ? { id: next.id, days: Math.min(next.warmupDay, GATE.days), checks: Math.min(next.checks, GATE.checks) } : null,
  };
}
