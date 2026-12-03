/** PR #33: the Copilot shield (no PII to any provider), the free failover chain, and the live snapshot. */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { answer, clean, SYSTEM } from "../src/lib/copilot/answer";
import { isHinglish } from "../src/lib/copilot/fallback";
import { ask } from "../src/lib/copilot/providers";
import { handleOf, hasPii, scrub } from "../src/lib/copilot/scrub";
import { loadSnapshot } from "../src/lib/copilot/snapshot";
import { createWorld, URL_ } from "./db-kit";

const SNAP: any = { at: "x", flags: { GLOBAL_SEND_ENABLED: false, DRY_RUN: true, APPROVAL_MODE: true }, checks: [{ check: "Mailbox auth", level: "ok", detail: "0 auth-paused" }], backup: null, ntfy: { connected: true },
  leads: { Total: 90, NEW: 84, APPROVED: 0, REPLIED: 0 }, sends: { today: { warm: 5, e1: 0, fu: 0 }, all: { warm: 9, e1: 0, fu: 0 } }, replies: { pending: 1, over_30m: 0 },
  fleet: [{ mailbox: "yashvi", stage: "WARMUP Day 3/21", status: "WARMUP", warmup_day: 3, health: 40, inbox_pct: null, spam_pct: null, bounce_pct: 0, sent_today: 2, daily_cap: 5, graduation: { passed: false, still_needed: ["11 more warm-up day(s) needed"] } }], copy_angles: [], recent_events: [] };
const ok = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });
const KEYS = { GROQ_API_KEY: "gsk_test_key_value_123456", GEMINI_API_KEY: "AIzaTestKeyValue1234567890abc" };

describe("scrub", () => {
  it("removes emails, links and secrets", () => {
    const t = scrub("mail jane.doe@acme.example see https://x.example/a?b=1 token gsk_abcdefghij1234567890 and gAAAAABabc123def456 call 919876543210");
    expect(t).not.toMatch(/@|https?:|gsk_|gAAAAA|9198765/);
    expect(hasPii(t)).toBe(false);
  });
  it("masks a mailbox to its first word", () => { expect(handleOf("tanu.itcodlab.com@gmail.com")).toBe("tanu"); expect(handleOf("")).toBe("mailbox"); });
  it("cleans chat history: roles, length, count", () => {
    const m = clean([...Array(14).fill({ role: "user", content: "a@b.example hi" }), { role: "system", content: "x".repeat(3000) }]);
    expect(m.length).toBe(10); expect(m.every((x) => x.content.length <= 1000 && !x.content.includes("@"))).toBe(true); expect(m.at(-1)!.role).toBe("user");
  });
});

describe("providers", () => {
  it("uses Groq 120b first when only the Groq key is set, read-only (no tools), key only in the header", async () => {
    const calls: any[] = [];
    const r = await ask("sys", [{ role: "user", content: "hi" }], { GROQ_API_KEY: KEYS.GROQ_API_KEY }, async (u, i: any) => { calls.push({ u: String(u), i }); return ok({ choices: [{ message: { content: "done" } }] }); });
    expect(r).toEqual({ text: "done", provider: "groq:gpt-oss-120b" });
    expect(JSON.parse(calls[0].i.body).model).toBe("openai/gpt-oss-120b");
    expect(JSON.parse(calls[0].i.body).tools).toBeUndefined();
    expect(calls[0].i.body).not.toContain("gsk_");
  });
  it("Gemini is primary when its key is set, even with no Groq key", async () => {
    const seen: string[] = [];
    const f = async (u: any) => { seen.push(String(u).split("models/")[1].split(":")[0]); return ok({ candidates: [{ content: { parts: [{ text: "gem" }] } }] }); };
    expect((await ask("s", [{ role: "user", content: "q" }], { GEMINI_API_KEY: KEYS.GEMINI_API_KEY }, f as any))?.provider).toBe("gemini:2.5-flash");
    expect((await ask("s", [{ role: "user", content: "q" }], { ...KEYS, GEMINI_MODEL: "gemini-2.5-pro" }, f as any))?.provider).toBe("gemini:2.5-pro");
    expect(seen).toEqual(["gemini-2.5-flash", "gemini-2.5-pro"]);
  });
  it("falls Gemini 2.5 -> 2.0 -> Groq 120b -> 20b -> nothing", async () => {
    const seen: string[] = [];
    const f = (groqOk: boolean) => async (u: any, i: any) => {
      const url = String(u); seen.push(url.includes("gemini") ? url.split("models/")[1].split(":")[0] : JSON.parse(i.body).model);
      if (url.includes("gemini")) return new Response("{}", { status: 429 });
      return groqOk && JSON.parse(i.body).model === "openai/gpt-oss-20b" ? ok({ choices: [{ message: { content: "ok" } }] }) : new Response("{}", { status: 429 });
    };
    expect((await ask("s", [{ role: "user", content: "q" }], KEYS, f(true) as any))?.provider).toBe("groq:gpt-oss-20b");
    expect(seen).toEqual(["gemini-2.5-flash", "gemini-2.0-flash", "openai/gpt-oss-120b", "openai/gpt-oss-20b"]);
    expect(await ask("s", [{ role: "user", content: "q" }], KEYS, f(false) as any)).toBeNull();
    expect(await ask("s", [{ role: "user", content: "q" }], {}, (() => { throw new Error("no call"); }) as any)).toBeNull();
  });
  it("never uses the retired llama models", async () => {
    const bodies: string[] = [];
    await ask("s", [{ role: "user", content: "q" }], KEYS, (async (_u: any, i: any) => { bodies.push(i.body); return new Response("{}", { status: 429 }); }) as any);
    expect(bodies.join()).not.toMatch(/llama/);
  });
});

describe("answer", () => {
  it("sends the provider nothing that looks like an email, link or secret, even if the user types one", async () => {
    let sent = "";
    const out = await answer(SNAP, [{ role: "user", content: "status of jane@acme.example at https://acme.example please" }], KEYS, (async (_u: any, i: any) => { sent += i.body; return ok({ choices: [{ message: { content: "ok" } }] }); }) as any);
    expect(out.ai).toBe(true);
    expect(hasPii(sent)).toBe(false);
    expect(sent).not.toContain("gsk_test_key");
  });
  it("without any key still answers with the live summary, in Hinglish when asked in Hinglish", async () => {
    const hi = await answer(SNAP, [{ role: "user", content: "Abhi system ka status kya hai?" }], {});
    expect(hi.ai).toBe(false); expect(hi.provider).toBe("built-in"); expect(hi.reply).toMatch(/Sending OFF/); expect(hi.reply).toMatch(/Mailboxes: WARMUP 1/); expect(hi.reply).toMatch(/Koi mailbox spam ya pause mein nahi/);
    const en = await answer(SNAP, [{ role: "user", content: "what is the status" }], {});
    expect(en.reply).toMatch(/No mailbox is in spam or pause/);
    expect(en.status).toEqual({ groq: false, gemini: false });
  });
  it("detects Hinglish and puts the language rule in the prompt", () => {
    expect(isHinglish("kya haal hai")).toBe(true); expect(isHinglish("how are the mailboxes")).toBe(false);
    expect(SYSTEM(SNAP, true)).toMatch(/Hinglish/); expect(SYSTEM(SNAP, false)).toMatch(/plain English/);
    expect(SYSTEM(SNAP, false)).toMatch(/read-only/);
  });
});

describe.skipIf(!URL_)("snapshot against Postgres", () => {
  let w: Awaited<ReturnType<typeof createWorld>>;
  beforeAll(async () => {
    w = await createWorld();
    await w.seed("INSERT INTO sender_accounts (tenant_id, email, provider, auth_type, sender_credentials_enc, geo_pool, status, warmup_day) VALUES ('agency_self', 'tanu.itcodlab.com@gmail.com', 'gmail', 'APP_PASSWORD', 'gAAAAAsecrettoken', 'US', 'WARMUP', 2)");
    await w.seed("INSERT INTO leads (tenant_id, email_lower, company_name, status) VALUES ('agency_self', 'jane@acme-secret.example', 'Acme', 'REPLIED')");
    await w.seed("INSERT INTO approval_queue (tenant_id, lead_id, from_email, reply_visible_text, intent_class, status) SELECT 'agency_self', id, 'jane@acme-secret.example', 'my private reply body xyz', 'POSITIVE', 'PENDING' FROM leads");
  });
  afterAll(async () => { await w.drop(); });
  it("holds counts and masked mailbox names only: no email, reply text, token or link", async () => {
    const s = await loadSnapshot("agency_self");
    const text = JSON.stringify(s);
    expect(s.fleet[0].mailbox).toBe("tanu");
    expect(s.leads.REPLIED).toBe(1);
    expect((s.replies as any).pending).toBe(1);
    for (const secret of ["acme-secret", "private reply body", "gAAAAA", "gmail.com", "itcodlab"]) expect(text).not.toContain(secret);
    expect(hasPii(text)).toBe(false);
    expect(hasPii(SYSTEM(s, false))).toBe(false);
  });
});
