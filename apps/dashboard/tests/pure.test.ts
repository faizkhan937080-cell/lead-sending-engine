import { describe, expect, it } from "vitest";
import { safeMeta } from "../src/lib/db/audit";
import { allHealthy, evaluate, type DiagInput } from "../src/lib/diagnostics";
import { ceilingFor, clampDailyLimit, lowerOnly } from "../src/lib/limits";
import { buildMcpPayload } from "../src/lib/mcp-payload";
import { slaBand } from "../src/lib/sla";
import { statusLabel } from "../src/lib/status";

const GOOD: DiagInput = { guardOk: true, complianceOk: true, badCountry: 0, bouncePct: 0.4, spamPct: 0, heartbeatMin: 5, syncAgeHours: 2,
  deadLetterPct: 0, driveOk: true, dncLag: 0, dncAgeHours: 1, authPaused: 0, incubating: 2 };

describe("SD3 ceilings", () => {
  it("clamps at the guard ceilings and fails closed on garbage", () => {
    expect(clampDailyLimit("gmail", 99)).toBe(15);
    expect(clampDailyLimit("google_workspace", 99)).toBe(50);
    expect(clampDailyLimit("mystery", 99)).toBe(15);
    expect([clampDailyLimit("gmail", "x"), clampDailyLimit("gmail", -3), clampDailyLimit("gmail", NaN)]).toEqual([0, 0, 0]);
    expect(ceilingFor(" ZOHO ")).toBe(50);
  });
  it("only lowers: a raise or a limit above the ceiling is refused", () => {
    expect(lowerOnly("gmail", 15, 10)).toEqual({ ok: true, limit: 10 });
    expect(lowerOnly("gmail", 10, 12)).toEqual({ ok: false, code: "LIMIT_CAN_ONLY_LOWER" });
    expect(lowerOnly("gmail", 40, 40)).toEqual({ ok: true, limit: 15 });
  });
});

describe("SD13 SLA badge", () => {
  it("is green under 15, amber to 30, red after", () => {
    expect([0, 14, 15, 30, 31].map(slaBand)).toEqual(["green", "green", "amber", "amber", "red"]);
  });
});

describe("SD19 diagnostics", () => {
  it("is 8 green checks when healthy", () => { const c = evaluate(GOOD); expect(c).toHaveLength(8); expect(allHealthy(c)).toBe(true); });
  it.each([
    ["guard", { guardOk: false }, "fail"], ["compliance", { badCountry: 2 }, "fail"], ["deliver", { bouncePct: 2.1 }, "fail"],
    ["deliver", { spamPct: 0.1 }, "fail"], ["heartbeat", { heartbeatMin: 31 }, "fail"], ["sync", { deadLetterPct: 5 }, "fail"],
    ["sync", { syncAgeHours: 25 }, "fail"], ["drive", { driveOk: null }, "warn"], ["dnc", { dncLag: 3, dncAgeHours: 40 }, "warn"], ["auth", { authPaused: 1 }, "fail"],
  ] as const)("%s turns %j into %s", (id, over, level) => {
    expect(evaluate({ ...GOOD, ...over }).find((c) => c.id === id)?.level).toBe(level);
  });
});

describe("DS2 audit metadata", () => {
  it("drops PII keys and email-looking values", () => {
    const out = safeMeta({ result: "SENT", count: 3, email: "a@b.com", reply_text: "hi", note: "mail me at a@b.com", ok: true });
    expect(out).toEqual({ result: "SENT", count: 3, note: "[removed]", ok: true });
  });
});

describe("OS4 agent endpoint", () => {
  it("is built from counts only: no address or text can appear", () => {
    const payload = buildMcpPayload({ metrics: { emails_sent_today: 4, mailboxes: [{ sender: "sender_1", status: "ACTIVE", bounce_rate_14d_pct: 0, sent_14d: 30 }], problems: [["COPY_ERRORS", 2, "fix lead data"]] },
      rolledUpAt: null, flags: { GLOBAL_SEND_ENABLED: true }, unread: 3, crm: [{ stage: "WON", n: 1 }], senders: [], syncedAt: null, checks: evaluate(GOOD), countries: [], allTimeSent: 9 } as never);
    const text = JSON.stringify(payload);
    expect(text).not.toMatch(/@/);
    expect(payload.mailboxes.by_status).toEqual({ ACTIVE: 1 });
    expect(payload.problems).toEqual([{ code: "COPY_ERRORS", count: 2 }]);
  });
});

describe("labels", () => { it("shows warm-up day", () => { expect(statusLabel("WARMUP", 4)).toBe("WARMUP Day 4/14"); expect(statusLabel("ACTIVE", 0)).toBe("ACTIVE"); }); });

import { reasonText } from "../src/lib/queries/copy";

describe("L6 COPY_ERROR reason (Screen 4)", () => {
  it("shows the exact stored reason in plain words", () => {
    expect(reasonText("spam_word")).toContain("spam word");
    expect(reasonText("word_count,link_in_email_1")).toContain("40-85");
    expect(reasonText("word_count,link_in_email_1")).toContain("Email 1");
  });
  it("falls back for old rows and never echoes long unknown text", () => {
    expect(reasonText(null)).toContain("not recorded");
    expect(reasonText("x".repeat(90))).toHaveLength(`Render guard rule: ${"x".repeat(40)}`.length);
  });
});
