/** PR #20: Bulk Add Mailboxes. Parsing, per-line isolation, caps and defaults (no network, no database). */
import { describe, expect, it } from "vitest";
import { bulkAdd } from "../src/lib/services/bulk-mailboxes";
import { duplicates, parseBulk } from "../src/lib/services/bulk-parse";
import { actor } from "./db-kit";

const PW = "abcd efgh ijkl mnop";

describe("parseBulk", () => {
  it("defaults region US, cap 5, strips spaces from the password, lowercases the email", () => {
    const [r] = parseBulk(`Tanu@Gmail.com | ${PW} | Tanu`);
    expect(r).toMatchObject({ email: "tanu@gmail.com", password: "abcdefghijklmnop", geoPool: "US", cap: 5, displayName: "Tanu", provider: "gmail" });
    expect(r.error).toBeUndefined();
  });
  it("fails ONLY the line whose password is not exactly 16 characters", () => {
    const rows = parseBulk(`a@gmail.com | abcd efgh ijkl mno | A\nb@gmail.com | ${PW} | B`);
    expect(rows[0].error).toBe("BAD_PASSWORD_LENGTH_15");
    expect(rows[1].error).toBeUndefined();
  });
  it("clamps cap to the free-Gmail ceiling (15), rejects bad region, email and cap", () => {
    expect(parseBulk(`a@gmail.com | ${PW} | A | US | 500`)[0].cap).toBe(15);
    expect(parseBulk(`a@gmail.com | ${PW} | A | EU`)[0].error).toBe("BAD_POOL");
    expect(parseBulk(`nope | ${PW}`)[0].error).toBe("BAD_EMAIL");
    expect(parseBulk(`a@gmail.com | ${PW} | A | IN | x`)[0].error).toBe("BAD_CAP");
  });
  it("skips blank lines, never drops a line (26+ marked OVER_LIMIT), flags a repeated email", () => {
    expect(parseBulk("\n\n")).toHaveLength(0);
    const many = parseBulk(Array.from({ length: 40 }, (_, i) => `m${i}@gmail.com | ${PW}`).join("\n"));
    expect(many).toHaveLength(40);
    expect(many.filter((r) => r.error === "OVER_LIMIT")).toHaveLength(15);
    const d = duplicates(parseBulk(`a@gmail.com | ${PW}\na@gmail.com | ${PW}`));
    expect(d[1].error).toBe("DUPLICATE_LINE");
  });
});

describe("bulkAdd", () => {
  const text = `ok@gmail.com | ${PW} | Ok\nshort@gmail.com | abc | S\nbadlogin@gmail.com | ${PW} | B\nboom@gmail.com | ${PW} | X`;
  const deps = {
    add: async (_a: unknown, r: { email: string }) => {
      if (r.email.startsWith("boom")) throw new Error("network");
      return { code: r.email.startsWith("badlogin") ? "SMTP_FAILED" : "SENDER_ADDED" };
    },
    promote: async () => ({ code: "WARMUP_SET" }),
  };
  it("one failing line never stops the others, and every line gets a clear result", async () => {
    const out = await bulkAdd(actor(), text, deps as never, async () => undefined);
    expect(out.map((o) => [o.email, o.ok, o.reason])).toEqual([
      ["ok@gmail.com", true, "WARMUP, cap 5, US"], ["short@gmail.com", false, "BAD_PASSWORD_LENGTH_3"],
      ["badlogin@gmail.com", false, "SMTP_FAILED"], ["boom@gmail.com", false, "ERROR"]]);
  });
  it("never puts the password in any result", async () => {
    expect(JSON.stringify(await bulkAdd(actor(), text, deps as never, async () => undefined))).not.toContain("abcdefgh");
  });
});

import { afterAll, beforeAll } from "vitest";
import { real } from "../src/lib/services/bulk-mailboxes";
import { createWorld, URL_ } from "./db-kit";

describe.skipIf(!URL_)("promote against Postgres", () => {
  let w: Awaited<ReturnType<typeof createWorld>>;
  beforeAll(async () => {
    w = await createWorld();
    await w.seed("INSERT INTO organizations (tenant_id, name) VALUES ('agency_self', 'A')");
    await w.seed("INSERT INTO sender_accounts (email, provider, auth_type, sender_credentials_enc, geo_pool, status) VALUES ('p@gmail.example', 'gmail', 'APP_PASSWORD', 'gAAAAAx', 'US', 'INCUBATION')");
  });
  afterAll(async () => { await w?.drop(); });
  it("moves a fresh mailbox to WARMUP with the clamped cap and audits it without the email", async () => {
    const row = { n: 1, email: "p@gmail.example", password: "x", displayName: "", geoPool: "US", provider: "gmail", cap: 500 };
    expect((await real.promote(actor(), row)).code).toBe("WARMUP_SET");
    const s = (await w.seed("SELECT status, daily_limit FROM sender_accounts WHERE email = 'p@gmail.example'")).rows[0];
    expect(s).toMatchObject({ status: "WARMUP", daily_limit: 15 });
    const a = (await w.seed("SELECT target_id, metadata_json FROM admin_audit_log WHERE action = 'BULK_SET_SENDER'")).rows[0];
    expect(a.target_id).toBeNull();
    expect(JSON.stringify(a.metadata_json)).not.toContain("gmail");
    expect((await real.promote(actor(), row)).code).toBe("NOT_ALLOWED");
  });
});
