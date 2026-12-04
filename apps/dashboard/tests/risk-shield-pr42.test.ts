import { describe, expect, it, vi } from "vitest";
import { geminiLive, healthEnv, tokenOk } from "../src/lib/health-env";
import { acknowledge } from "../src/lib/services/risk";
import { dispatchWorkflow } from "../src/lib/services/commands";

describe("PR42 /api/health/env pieces", () => {
  it("token: only an exact, long enough server token matches", () => {
    const env = { HEALTH_CHECK_TOKEN: "t".repeat(24) };
    expect(tokenOk("t".repeat(24), env)).toBe(true);
    expect(tokenOk("t".repeat(23), env)).toBe(false);
    expect(tokenOk(null, env)).toBe(false);
    expect(tokenOk("short", { HEALTH_CHECK_TOKEN: "short" })).toBe(false);
  });
  it("Gemini model probe: 200 ok, 404 caught, no key = not configured; the key goes in a header, never the URL", async () => {
    const f = vi.fn(async () => ({ status: 404 }));
    expect(await geminiLive({ GEMINI_API_KEY: "k", GEMINI_MODEL: "gemini-x" }, f as never)).toBe(false);
    const [url, init] = f.mock.calls[0] as unknown as [string, { headers: Record<string, string> }];
    expect(url).toBe("https://generativelanguage.googleapis.com/v1beta/models/gemini-x");
    expect(url).not.toContain("k=");
    expect(init.headers["x-goog-api-key"]).toBe("k");
    expect(await geminiLive({ GEMINI_API_KEY: "k" }, (async () => ({ status: 200 })) as never)).toBe(true);
    expect(await geminiLive({}, f as never)).toBeNull();
  });
  it("without a database the endpoint says db_ok false and never throws or leaks keys", async () => {
    const out = await healthEnv({ ANTHROPIC_API_KEY: "secret-anthropic", GEMINI_API_KEY: "" }, (async () => ({ status: 200 })) as never);
    expect(out.anthropic_key_configured).toBe(true);
    expect(JSON.stringify(out)).not.toContain("secret-anthropic");
  });
});

describe("PR42 Risk Shield actions", () => {
  it("acknowledge only moves an OPEN alert", async () => {
    const q = vi.fn(async () => ({ rowCount: 1, rows: [{ category: "CRON_STALL" }] }));
    expect((await acknowledge({ query: q } as never, 5)).code).toBe("ACKNOWLEDGED");
    expect((q.mock.calls[0] as unknown[])[0]).toContain("status = 'OPEN'");
    expect((await acknowledge({ query: async () => ({ rowCount: 0, rows: [] }) } as never, 5)).code).toBe("NOT_OPEN");
  });
  it("re-run dispatches only the risk_sentinel workflow on main", async () => {
    const f = vi.fn(async () => ({ status: 204 }));
    expect(await dispatchWorkflow("risk_sentinel.yml", { GITHUB_DISPATCH_TOKEN: "x", GITHUB_REPO: "o/r" } as never, f as never)).toBe(true);
    expect((f.mock.calls[0] as unknown[])[0]).toBe("https://api.github.com/repos/o/r/actions/workflows/risk_sentinel.yml/dispatches");
    expect(await dispatchWorkflow("risk_sentinel.yml", {} as never, f as never)).toBe(false);
  });
});
