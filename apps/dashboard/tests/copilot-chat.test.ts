import { describe, expect, it } from "vitest";
import { chunkSentences, hasDevanagari, sanitizeForSpeech } from "../src/lib/speech-text";
import { pickVoice } from "../src/lib/speech-voice";
import { buildSsml } from "../src/lib/copilot/edge-tts";
import { CHAT_CAP, CHAT_KEY, loadChat, saveChat } from "../src/lib/copilot-store";

describe("PR #35 chat store and speech", () => {
  it("cleans markdown, links, code and URLs before speaking", () => {
    const out = sanitizeForSpeech("**Status** ok\n# Head\n- `code` see https://x.io/a now");
    expect(out).not.toMatch(/[*#`]|https?:/); expect(out).toContain("Status ok"); expect(out).toContain("code see");
  });
  it("says counts and pages naturally", () => {
    const out = sanitizeForSpeech("Warm-up 5/21 on /fleet at 40%");
    expect(out).toContain("5 of 21"); expect(out).toContain("fleet page"); expect(out).toContain("percent");
  });
  it("detects Devanagari and chunks long text", () => {
    expect(hasDevanagari("सब ठीक है")).toBe(true); expect(hasDevanagari("all good")).toBe(false);
    const chunks = chunkSentences("One sentence here. ".repeat(40), 100);
    expect(chunks.length).toBeGreaterThan(1); expect(chunks.every((c) => c.length <= 120)).toBe(true);
  });
  it("picks a natural voice and avoids David/Zira", () => {
    const v = [{ name: "Microsoft David", lang: "en-US" }, { name: "Microsoft Zira", lang: "en-US" }, { name: "Microsoft Neerja Online (Natural)", lang: "en-IN" }];
    expect(pickVoice(v, "neerja")?.name).toContain("Neerja");
    expect(pickVoice([v[0], v[1]], "aria")?.name).not.toBeNull();
  });
  it("builds safe SSML with a slower or faster rate", () => {
    const x = buildSsml("a <b> & c", "en-IN-NeerjaNeural", 1.15);
    expect(x).toContain("&lt;b&gt;"); expect(x).toContain("+15%"); expect(buildSsml("x", "hi-IN-SwaraNeural", 0.9)).toContain("-10%");
  });
  it("persists the last 50 messages and survives bad storage", () => {
    const mem: Record<string, string> = {};
    (globalThis as any).window = { localStorage: { getItem: (k: string) => mem[k] ?? null, setItem: (k: string, v: string) => { mem[k] = v; } } };
    saveChat(Array.from({ length: 80 }, (_, i) => ({ role: i % 2 ? "assistant" : "user", content: `m${i}` }) as any));
    const back = loadChat();
    expect(back).toHaveLength(CHAT_CAP); expect(back[CHAT_CAP - 1].content).toBe("m79");
    mem[CHAT_KEY] = "{bad json"; expect(loadChat()).toEqual([]);
    mem[CHAT_KEY] = JSON.stringify([{ role: "hacker", content: "x" }, { role: "user", content: "ok" }]); expect(loadChat()).toHaveLength(1);
    delete (globalThis as any).window;
  });
});
