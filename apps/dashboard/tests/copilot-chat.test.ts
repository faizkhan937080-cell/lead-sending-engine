import { describe, expect, it } from "vitest";
import { speakable, voiceLang } from "../src/lib/speech";
import { CHAT_CAP, CHAT_KEY, loadChat, saveChat } from "../src/lib/copilot-store";

describe("PR #35 chat store and speech", () => {
  it("cleans markdown, links and code before speaking", () => {
    expect(speakable("**Status** ok\n# Head\n- `code` see https://x.io/a now")).toBe("Status ok Head code see now");
  });
  it("prefers hi-IN for Devanagari, else en-IN", () => {
    expect(voiceLang("सब ठीक है")).toBe("hi-IN"); expect(voiceLang("all good")).toBe("en-IN");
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
