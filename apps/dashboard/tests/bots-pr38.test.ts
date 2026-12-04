import { describe, expect, it, vi } from "vitest";
import { botLabel, botTone } from "../src/components/BotRing";
import { approveReferred, confirmBot, markHuman } from "../src/lib/services/bots";

const actor = { tenant: "agency_self", email: "owner@example.com" } as never;
const tx = (rows: Record<string, unknown[]>) => {
  const q = vi.fn(async (sql: string, _p?: unknown[]) => {
    const hit = Object.keys(rows).find((k) => sql.includes(k));
    return { rows: hit ? rows[hit] : [], rowCount: hit ? rows[hit].length : 0 };
  });
  return { c: { query: q } as never, q };
};

describe("PR38 bot ring", () => {
  it("is green under 50, amber 50-94, red 95-100", () => {
    expect([0, 49].map(botTone)).toEqual(["#16a34a", "#16a34a"]);
    expect([50, 94].map(botTone)).toEqual(["#d97706", "#d97706"]);
    expect([95, 100].map(botTone)).toEqual(["#dc2626", "#dc2626"]);
    expect([0, 60, 99].map(botLabel)).toEqual(["Human", "Possible bot", "Confirmed bot"]);
  });
});

describe("PR38 bot verdicts", () => {
  it("Confirm Bot moves the row to BOT and remembers the fingerprint as BOT", async () => {
    const { c, q } = tx({ "UPDATE approval_queue": [{ bot_fingerprint: "fp1" }] });
    expect((await confirmBot(c, actor, 7)).code).toBe("BOT_CONFIRMED");
    expect(q.mock.calls[0][0]).toContain("intent_class = 'BOT'");
    expect(q.mock.calls[1]).toEqual([expect.stringContaining("bot_feedback_rules"), ["agency_self", "fp1", "BOT"]]);
  });
  it("Mark as Human puts it back to review at 0% and remembers HUMAN", async () => {
    const { c, q } = tx({ "UPDATE approval_queue": [{ bot_fingerprint: "fp2" }] });
    expect((await markHuman(c, actor, 8)).code).toBe("MARKED_HUMAN");
    expect(q.mock.calls[0][0]).toContain("bot_probability = 0");
    expect(q.mock.calls[1][1]).toEqual(["agency_self", "fp2", "HUMAN"]);
  });
  it("a missing row changes nothing else", async () => {
    const { c, q } = tx({});
    expect((await markHuman(c, actor, 9)).code).toBe("NOT_FOUND");
    expect(q).toHaveBeenCalledTimes(1);
  });
  it("Approve Referred Contact makes one lead from the referral only", async () => {
    const { c, q } = tx({ "bot_referral->>'email'": [{ email: "new@example.com" }], "INSERT INTO leads": [{ id: 1 }] });
    expect((await approveReferred(c, actor, 3)).code).toBe("REFERRAL_APPROVED");
    expect(q.mock.calls[1][1]).toEqual(["agency_self", "new@example.com"]);
  });
  it("no referral on the row means no lead", async () => {
    const { c } = tx({});
    expect((await approveReferred(c, actor, 3)).code).toBe("NO_REFERRAL");
  });
});
