import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it, vi } from "vitest";
import { scoreTone } from "../src/components/ScoreRing";
import { decide, isRoutine, type GateIn } from "../src/lib/reply-brain/gate";
import { brainKey, brainModel, deepScoreWithClaude, draftWithClaude, parseBrain, polishWithClaude } from "../src/lib/reply-brain/claude";
import { formatPacket, stageLabel } from "../src/lib/reply-brain/packet";
import { score, spamSafety, WEIGHTS } from "../src/lib/reply-brain/score";
import { cancelAuto, effective, queueAuto, setMode, UNDO_MINUTES, type Toggles } from "../src/lib/services/ai-reply";

const actor = { tenant: "agency_self", email: "owner@example.com" } as never;
const tx = (rows: Record<string, unknown[]> = {}) => {
  const q = vi.fn(async (sql: string, _p?: unknown[]) => { const k = Object.keys(rows).find((x) => sql.includes(x)); return { rows: k ? rows[k] : [], rowCount: k ? rows[k].length : 0 }; });
  return { c: { query: q } as never, q };
};
const ok: GateIn = { global: true, mailbox: true, thread: true, botPct: 3, confidence: 92, intent: "ROUTINE", text: "Yes please send the list", l6: 20, quality: 90 };

describe("PR39 score", () => {
  it("weights add up to 100", () => expect(Object.values(WEIGHTS).reduce((a, b) => a + b, 0)).toBe(100));
  const good = "Hi Ravi,\n\nThe site takes about 2.1 seconds to load, and the list covers the three fixes that speed it up. The price depends on which fixes you pick, and I can share a clear quote today. Would a short call on Thursday work for you?\n\nBest,\nYashvi";
  it("a clear on-topic reply scores high, an empty one zero", () => {
    expect(score({ body: good, question: "send the list and tell me what it costs", pointers: [{ label: "list", keys: ["list"] }, { label: "call", keys: ["call"] }], senderName: "Yashvi Shah" }).total).toBeGreaterThanOrEqual(85);
    expect(score({ body: "" }).total).toBe(0);
  });
  it("L6 spam safety is offline and drops for hype, links and shouting", () => {
    expect(spamSafety(good)).toBe(20);
    expect(spamSafety("FREE guaranteed WINNER!!! click here https://a.example https://b.example NOW")).toBeLessThanOrEqual(5);
  });
  it("ring colours", () => expect([20, 60, 90].map(scoreTone)).toEqual(["#dc2626", "#d97706", "#16a34a"]));
});

describe("PR39 five-check auto-queue gate", () => {
  it("queues only when all five pass", () => expect(decide(ok)).toEqual({ queue: true, failed: [] }));
  it.each([
    ["a switch is OFF", { thread: false }], ["bot probability", { botPct: 15 }], ["confidence", { confidence: 84 }],
    ["routine intent", { intent: "PRICING" }], ["spam check or quality", { quality: 84 }],
  ])("blocks on %s", (word, patch) => { const r = decide({ ...ok, ...patch } as GateIn); expect(r.queue).toBe(false); expect(r.failed.join(" ")).toContain(word.split(" ")[0]); });
  it("pricing, legal, angry, DNC and custom scope stay Auto-Draft only", () => {
    for (const t of ["what is your pricing", "my lawyer will call", "this is spam", "remove me from the list", "need custom scope"]) expect(isRoutine("ROUTINE", t)).toBe(false);
    expect(isRoutine("ROUTINE", "Yes, send the list")).toBe(true);
  });
});

describe("PR39 Claude only", () => {
  it("no key = pending and no network call", async () => {
    const f = vi.fn();
    expect(brainKey({})).toBeNull();
    expect(await draftWithClaude("p", {}, f as never)).toEqual({ pending: true });
    expect(await polishWithClaude("p", "d", {}, f as never)).toEqual({ pending: true });
    expect(await deepScoreWithClaude("p", "d", {}, f as never)).toEqual({ pending: true });
    expect(f).not.toHaveBeenCalled();
  });
  it("with a key it calls only api.anthropic.com with the Claude model", async () => {
    const f = vi.fn(async () => ({ ok: true, json: async () => ({ content: [{ text: '{"draft":"Hello","confidence":90,"intent":"ROUTINE","pointers":[{"label":"a","keys":["x"]}]}' }] }) }));
    const r = await draftWithClaude("packet", { ANTHROPIC_API_KEY: "k" }, f as never);
    expect(r).toMatchObject({ pending: false, brain: { draft: "Hello", confidence: 90 } });
    const [url, init] = f.mock.calls[0] as unknown as [string, { body: string }];
    expect(url).toBe("https://api.anthropic.com/v1/messages");
    expect(JSON.parse(init.body).model).toBe(brainModel({}));
    expect(brainModel({})).toBe("claude-sonnet-4-5");
    expect(brainModel({ CLAUDE_REPLY_MODEL: "claude-x" })).toBe("claude-x");
  });
  it("bad Claude output is rejected, not guessed", () => expect(parseBrain("not json")).toBeNull());
  it("the reply brain never names the cheap Copilot models", () => {
    const dir = join(__dirname, "..", "src", "lib", "reply-brain");
    for (const f of readdirSync(dir)) expect(readFileSync(join(dir, f), "utf8")).not.toMatch(/gemini|groq|flash-lite|generativelanguage/i);
  });
});

describe("PR39 packet and switches", () => {
  it("packet carries persona, company, audit, offer, stage, bot % and chronology", () => {
    const p = formatPacket({ persona: { name: "Joni D", mailbox: "joni@x.example" }, lead: { company_name: "Acme", audit_fact: "slow 2.1s", signal_category: "SLOW_SITE" }, botPct: 4,
      thread: [{ label: "Email 1", from: "joni@x.example", subject: "s", body: "hi" }, { label: "Lead reply", from: "a@b.example", subject: "Re: s", body: "yes" }] });
    for (const w of ["Joni D", "Acme", "slow 2.1s", "Website speed fixes", "E1 → Replied", "4%", "[2] Lead reply"]) expect(p).toContain(w);
    expect([0, 1, 3].map(stageLabel)).toEqual(["New", "E1 → Replied", "FU2 → Replied"]);
  });
  it("any level OFF means no AI send", () => {
    const t = (g: "AI_AUTO" | "MANUAL", m: "AI_AUTO" | "MANUAL", th?: "MANUAL"): Toggles => ({ global: g, mailbox: { "5": m }, thread: th ? { "9": th } : {} });
    expect(effective(t("AI_AUTO", "AI_AUTO"), 5, 9)).toBe(true);
    expect(effective(t("MANUAL", "AI_AUTO"), 5, 9)).toBe(false);
    expect(effective(t("AI_AUTO", "MANUAL"), 5, 9)).toBe(false);
    expect(effective(t("AI_AUTO", "AI_AUTO", "MANUAL"), 5, 9)).toBe(false);
    expect(effective(t("AI_AUTO", "AI_AUTO"), null, 9)).toBe(false);
  });
  it("setMode persists per level and refuses bad input", async () => {
    const { c, q } = tx();
    expect((await setMode(c, actor, "MAILBOX", "5", "AI_AUTO")).code).toBe("AI_AUTO_ON");
    expect(q.mock.calls[0][1]).toEqual(["agency_self", "MAILBOX", "5", "AI_AUTO"]);
    expect((await setMode(c, actor, "GLOBAL", "", "MANUAL")).code).toBe("MANUAL_ON");
    expect((await setMode(c, actor, "THREAD", "x", "MANUAL")).code).toBe("BAD_INPUT");
    expect((await setMode(c, actor, "BAD" as never, "", "MANUAL")).code).toBe("BAD_INPUT");
  });
  it("a queued auto-reply waits the 2-minute undo window; cancel works only while queued", async () => {
    const { c, q } = tx({ "INSERT INTO ai_reply_queue": [{ id: 4 }] });
    const r = await queueAuto(c, actor, { approvalId: 1, senderId: 2, subject: "Re: x", body: "b", confidence: 90, quality: 90 });
    expect(r).toMatchObject({ code: "AUTO_REPLY_QUEUED", queueId: 4 });
    expect(UNDO_MINUTES).toBe(2);
    expect(q.mock.calls[0][1]?.at(-1)).toBe(2);
    expect((await cancelAuto(tx({ "UPDATE ai_reply_queue": [{}] }).c, 4)).code).toBe("AUTO_REPLY_CANCELLED");
    expect((await cancelAuto(tx().c, 4)).code).toBe("TOO_LATE");
  });
});
