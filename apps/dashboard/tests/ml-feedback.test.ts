import { describe, expect, it } from "vitest";
import { scrubMeta } from "../src/lib/ml-feedback";

describe("ml feedback scrub (PR #34)", () => {
  it("keeps short tokens, numbers, booleans and drops anything PII-like", () => {
    const out = scrubMeta({ code: "QUEUED", n: 3, ok: true, email: "a@b.com", reply_body: "hi", note: "call me at home", link: "https://x.io/a", provider: "groq:gpt-oss" });
    expect(out).toEqual({ code: "QUEUED", n: 3, ok: true, provider: "groq:gpt-oss" });
    expect(JSON.stringify(out)).not.toMatch(/@|https?:|\s/);
  });
  it("caps the number of keys", () => {
    const big = Object.fromEntries(Array.from({ length: 40 }, (_, i) => [`k${i}`, i]));
    expect(Object.keys(scrubMeta(big)).length).toBeLessThanOrEqual(12);
  });
});
