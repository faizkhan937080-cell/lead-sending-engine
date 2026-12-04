/** PR #32: instant remove, clean re-add, reply templates, sample preview isolation. */
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { SAMPLES, samplesFor, isMode } from "../src/lib/inbox-samples";
import { fillTemplate, firstName, REPLY_TEMPLATES, signOff } from "../src/lib/reply-templates";
import { withTenant } from "../src/lib/db/tx";
import { removeSenderNow } from "../src/lib/services/sender-remove";
import { insertSender } from "../src/lib/services/senders";
import { loadFleet } from "../src/lib/queries/fleet";
import { createWorld, actor, URL_ } from "./db-kit";

describe("reply templates", () => {
  it("has the five templates and signs off with the pinned mailbox's first name", () => {
    expect(REPLY_TEMPLATES.map((t) => t.label)).toEqual(["Book 10-Min Call", "Send Quick Audit Notes", "Share Package / Pricing", "Follow Up Next Week", "Polite Close / Not Now"]);
    expect(fillTemplate("call", "Yashvi Shah").endsWith("Best,\nYashvi")).toBe(true);
    expect(fillTemplate("close", "Joni Dsouza").endsWith("Best,\nJoni")).toBe(true);
    expect(firstName("  ")).toBe("");
    expect(signOff(null)).toBe("Best");
  });
});

describe("sample preview", () => {
  it("is demo-only: invalid mail domains, three mailboxes, multi mode shows all three", () => {
    expect(samplesFor("multi").map((s) => s.sender)).toEqual(["yashvi", "joni", "tanu"]);
    expect(samplesFor("live")).toEqual([]);
    for (const s of Object.values(SAMPLES)) { expect(s.from.endsWith("@sample.invalid")).toBe(true); expect(s.to.endsWith(".invalid")).toBe(true); expect(s.thread).toHaveLength(2); }
    expect(isMode("multi") && !isMode("nope")).toBe(true);
  });
  it("the sample module never touches the database or the mail code", () => {
    const src = readFileSync(join(__dirname, "..", "src", "lib", "inbox-samples.ts"), "utf8") + readFileSync(join(__dirname, "..", "src", "components", "SampleInbox.tsx"), "utf8");
    expect(/from "[^"]*(db\/|services\/|actions\/|nodemailer)/.test(src)).toBe(false);
  });
  it("every dashboard page keeps files under 150 lines", () => {
    for (const f of readdirSync(join(__dirname, "..", "src", "components")).filter((n) => /Dropdown|FleetTable|SampleInbox|AddMenu|MailboxDetail/.test(n)))
      expect(readFileSync(join(__dirname, "..", "src", "components", f), "utf8").split("\n").length).toBeLessThan(150);
  });
});

describe.skipIf(!URL_)("remove and re-add against Postgres", () => {
  let w: Awaited<ReturnType<typeof createWorld>>;
  const a = actor();
  const sender = (email: string) => ({ email, provider: "gmail", geoPool: "US", displayName: "Tanu", password: "pw" });
  beforeAll(async () => { w = await createWorld(); process.env.FERNET_MASTER_KEY = Buffer.alloc(32, 7).toString("base64url"); });
  afterAll(async () => { await w.drop(); });
  const add = (email: string) => withTenant("agency_self", (c) => insertSender(c, "agency_self", sender(email)));

  it("removes at once: password overwritten, REMOVED, pinned leads freed, pending warm-up replies cancelled, audited", async () => {
    const id = Number((await add("tanu@gmail.com")).meta?.sender);
    await w.seed("UPDATE sender_accounts SET status = 'WARMUP', daily_limit = 5 WHERE id = $1", [id]);
    await w.seed("INSERT INTO leads (tenant_id, email_lower, sticky_sender_id) VALUES ('agency_self', 'x@y.example', $1)", [id]);
    await w.seed("INSERT INTO warmup_reply_queue (replier_sender_id, to_email, orig_message_id, orig_subject, reply_after) VALUES ($1, 'p@q.example', '<m>', 's', now())", [id]);
    expect((await removeSenderNow(a, id)).code).toBe("SENDER_REMOVED");
    expect((await w.seed("SELECT id FROM sender_accounts WHERE id = $1", [id])).rows).toHaveLength(0);   // no history: hard-deleted, no ghost row
    expect((await w.seed("SELECT sticky_sender_id FROM leads")).rows[0].sticky_sender_id).toBeNull();
    expect(Number((await w.seed("SELECT count(*) AS n FROM warmup_reply_queue")).rows[0].n)).toBe(0);
    const audit = (await w.seed("SELECT metadata_json FROM admin_audit_log WHERE action = 'REMOVE_SENDER'")).rows[0].metadata_json;
    expect(audit).toMatchObject({ result: "SENDER_REMOVED", from_status: "WARMUP", to_status: "DELETED", cancelled_replies: 1 });
    expect(JSON.stringify(audit)).not.toContain("tanu");
    expect((await loadFleet("agency_self")).map((r: any) => r.id)).not.toContain(id);
    expect((await removeSenderNow(a, id)).code).toBe("NOT_FOUND");
    expect((await removeSenderNow(a, 999999)).code).toBe("NOT_FOUND");
  });
  it("a mailbox WITH history is archived (REMOVED, password wiped), never shown, and re-adding upserts the same row", async () => {
    const id = Number((await add("keep@gmail.com")).meta?.sender);
    await w.seed("UPDATE sender_accounts SET status = 'WARMUP', daily_limit = 5 WHERE id = $1", [id]);
    const lead = Number((await w.seed("INSERT INTO leads (tenant_id, email_lower) VALUES ('agency_self', 'h@y.example') RETURNING id")).rows[0].id);
    await w.seed("INSERT INTO outreach_messages (tenant_id, lead_id, sender_id, status) VALUES ('agency_self', $1, $2, 'SENT')", [lead, id]);
    expect((await removeSenderNow(a, id)).code).toBe("SENDER_REMOVED");
    expect((await w.seed("SELECT status, daily_limit, sender_credentials_enc FROM sender_accounts WHERE id = $1", [id])).rows[0]).toEqual({ status: "REMOVED", daily_limit: 0, sender_credentials_enc: "gAAAAA-removed-mailbox" });
    expect((await loadFleet("agency_self")).map((r: any) => r.id)).not.toContain(id);
    expect((await removeSenderNow(a, id)).code).toBe("ALREADY_REMOVED");
    expect((await add("keep@gmail.com")).code).toBe("SENDER_ADDED");
    expect(Number((await w.seed("SELECT id FROM sender_accounts WHERE email = 'keep@gmail.com'")).rows[0].id)).toBe(id);
  });
  it("a failed/never-started (INCUBATION) mailbox is upserted on re-add, but a live WARMUP one is not overwritten", async () => {
    await add("early@gmail.com");
    expect((await add("early@gmail.com")).code).toBe("SENDER_ADDED");
    await w.seed("UPDATE sender_accounts SET status = 'WARMUP' WHERE email = 'early@gmail.com'");
    expect((await add("early@gmail.com")).code).toBe("ALREADY_EXISTS");
  });
});
