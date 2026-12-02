/** PR #14: Add to Suppression. Pure input rules, the generated free-mail list, and (with a database) queue + audit. */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { freemailModule } from "../scripts/freemail.mjs";
import { checkSuppression, isFreeMail } from "../src/lib/freemail";
import { queueSuppression } from "../src/lib/services/suppression";
import { createWorld, actor, URL_ } from "./db-kit";

describe("free-mail list", () => {
  it("the tracked TS copy equals config/freemail_domains.txt (run `npm run bootstrap` after editing the config)", () => {
    const text = readFileSync(join(__dirname, "..", "..", "..", "config", "freemail_domains.txt"), "utf8");
    const tracked = readFileSync(join(__dirname, "..", "src", "lib", "generated", "freemail.ts"), "utf8");
    expect(tracked).toBe(freemailModule(text));
  });
  it("matches the domain and its subdomains, not look-alikes", () => {
    expect(isFreeMail("gmail.com")).toBe(true);
    expect(isFreeMail("MAIL.Yahoo.com")).toBe(true);
    expect(isFreeMail("notgmail.com")).toBe(false);
    expect(isFreeMail("")).toBe(false);
  });
});

describe("checkSuppression", () => {
  it("cleans a domain and accepts a company domain", () => {
    expect(checkSuppression("DOMAIN", "  @ItCodLab.com ")).toEqual({ ok: true, scope: "DOMAIN", value: "itcodlab.com" });
  });
  it("rejects free-mail domains for DOMAIN scope only", () => {
    expect(checkSuppression("DOMAIN", "gmail.com")).toEqual({ ok: false, code: "REJECTED_FREEMAIL" });
    expect(checkSuppression("DOMAIN", "x.outlook.com")).toEqual({ ok: false, code: "REJECTED_FREEMAIL" });
    expect(checkSuppression("EMAIL", "a@gmail.com")).toEqual({ ok: true, scope: "EMAIL", value: "a@gmail.com" });
  });
  it("rejects bad input and bad scopes", () => {
    expect(checkSuppression("DOMAIN", "a@b.com")).toEqual({ ok: false, code: "BAD_VALUE" });
    expect(checkSuppression("DOMAIN", "no spaces.com")).toEqual({ ok: false, code: "BAD_VALUE" });
    expect(checkSuppression("EMAIL", "nope")).toEqual({ ok: false, code: "BAD_VALUE" });
    expect(checkSuppression("TEAM", "x.com")).toEqual({ ok: false, code: "BAD_SCOPE" });
  });
});

describe.skipIf(!URL_)("queueSuppression against Postgres", () => {
  let w: Awaited<ReturnType<typeof createWorld>>;
  beforeAll(async () => {
    w = await createWorld();
    await w.seed("INSERT INTO organizations (tenant_id, name) VALUES ('agency_self', 'A')");
  });
  afterAll(async () => { await w?.drop(); });

  it("queues one command and audits scope + result only (no address, no domain)", async () => {
    const out = await queueSuppression(actor(), "DOMAIN", "itcodlab.com");
    expect(out.code).toBe("QUEUED");
    const cmd = (await w.seed("SELECT command, payload_json, actor_email FROM dashboard_commands")).rows[0];
    expect(cmd).toMatchObject({ command: "ADD_SUPPRESSION", payload_json: { scope: "DOMAIN", value: "itcodlab.com" }, actor_email: "owner@example.com" });
    const audit = (await w.seed("SELECT action, metadata_json FROM admin_audit_log WHERE action = 'ADD_SUPPRESSION'")).rows[0];
    expect(audit.metadata_json).toEqual({ result: "QUEUED", scope: "DOMAIN" });
    expect(JSON.stringify(audit)).not.toContain("itcodlab");
  });

  it("a rejected free-mail domain queues nothing but is still audited", async () => {
    const before = Number((await w.seed("SELECT count(*) AS n FROM dashboard_commands")).rows[0].n);
    expect((await queueSuppression(actor(), "DOMAIN", "gmail.com")).code).toBe("REJECTED_FREEMAIL");
    expect(Number((await w.seed("SELECT count(*) AS n FROM dashboard_commands")).rows[0].n)).toBe(before);
    const row = (await w.seed("SELECT metadata_json FROM admin_audit_log WHERE metadata_json->>'result' = 'REJECTED_FREEMAIL'")).rows[0];
    expect(row.metadata_json).toEqual({ result: "REJECTED_FREEMAIL", scope: "DOMAIN" });
  });
});
