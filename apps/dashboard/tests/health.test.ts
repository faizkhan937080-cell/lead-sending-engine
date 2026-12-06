import { describe, expect, it } from "vitest";
import { nextOf, nextRun } from "../src/lib/cron";
import { graduation, healthScore, nextWarmup, rampToday, stageText, tierOf, type Health } from "../src/lib/health";
import { fillDays } from "../src/lib/queries/analytics";

const base: Health = { status: "WARMUP", warmupDay: 3, checks: 0, spanDays: 0, inboxPct: null, bouncePct: 0, spamPct: null };

describe("mailbox health score and tier", () => {
  it("a fresh warm-up mailbox has no inbox data and is on the watchlist", () => {
    expect(healthScore(base)).toBe(25 + 15 + Math.round((20 * 3) / 14));
    expect(tierOf(base)).toBe("Watchlist");
  });
  it("a mature clean ACTIVE mailbox is a top performer", () => {
    const h = { ...base, status: "ACTIVE", warmupDay: 20, checks: 30, spanDays: 20, inboxPct: 100, spamPct: 0 };
    expect(healthScore(h)).toBe(100);
    expect(tierOf(h)).toBe("Top Performer");
  });
  it("auto-paused, auth-paused or spam-heavy mailboxes go to the red tier", () => {
    expect(tierOf({ ...base, status: "AUTO_PAUSED" })).toBe("Going to Spam / Auto-Paused");
    expect(tierOf({ ...base, status: "AUTH_PAUSED" })).toBe("Going to Spam / Auto-Paused");
    expect(tierOf({ ...base, checks: 10, inboxPct: 60, spamPct: 40 })).toBe("Going to Spam / Auto-Paused");
  });
});

describe("graduation meter (same rule as engine/graduation.py)", () => {
  it("stays locked with an exact reason when data is missing", () => {
    const g = graduation(base);
    expect(g.passed).toBe(false);
    expect(g.reasons.join(" ")).toContain("no placement data yet");
    expect(stageText(base)).toBe("WARMUP Day 3/14");
  });
  it("passes only with 14 days, 10 checks over 14 days and 95% inbox", () => {
    const ok = { ...base, warmupDay: 14, checks: 12, spanDays: 15, inboxPct: 95 };
    expect(graduation(ok).passed).toBe(true);
    expect(stageText(ok)).toBe("READY");
    expect(graduation({ ...ok, inboxPct: 90 }).reasons[0]).toContain("below 95%");
    expect(graduation({ ...ok, spanDays: 5 }).passed).toBe(false);
  });
  it("ramp grows one a day up to twenty", () => {
    expect([1, 3, 4, 7, 8, 11, 12, 40].map(rampToday)).toEqual(["4-6", "4-6", "8-12", "8-12", "14-18", "14-18", "20-25", "20-25"]);
  });
});

describe("cron next run (UTC)", () => {
  const t = new Date("2026-12-04T10:07:30Z");
  it("handles steps, lists and the every-second-day backup line", () => {
    expect(nextRun("*/30 * * * *", t)?.toISOString()).toBe("2026-12-04T10:30:00.000Z");
    expect(nextRun("17 13,14,15 * * *", t)?.toISOString()).toBe("2026-12-04T13:17:00.000Z");
    expect(nextRun("0 2 */2 * *", t)?.toISOString()).toBe("2026-12-05T02:00:00.000Z");
    expect(nextOf(["5 * * * *", "30 3 1 * *"], t)?.toISOString()).toBe("2026-12-04T11:05:00.000Z");
    expect(nextRun("bad", t)).toBeNull();
  });
  it("the next warm-up round waits for the next UTC day once today's is done", () => {
    const now = new Date("2026-12-04T10:07:00Z");
    expect(nextWarmup("WARMUP", "2026-12-04", now)?.toISOString()).toBe("2026-12-05T00:00:00.000Z");
    expect(nextWarmup("WARMUP", "2026-12-03", now)?.toISOString()).toBe("2026-12-04T10:30:00.000Z");
    expect(nextWarmup("AUTO_PAUSED", null, now)).toBeNull();
  });
});

describe("trend days", () => {
  it("fills quiet days with zero and keeps order", () => {
    const d = fillDays([{ day: "2026-12-03", sent: 4, replies: 1 }], 3, new Date("2026-12-04T05:00:00Z"));
    expect(d).toEqual([{ day: "2026-12-02", sent: 0, replies: 0 }, { day: "2026-12-03", sent: 4, replies: 1 }, { day: "2026-12-04", sent: 0, replies: 0 }]);
  });
});
