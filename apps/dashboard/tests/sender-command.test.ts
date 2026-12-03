/** PR #18: Mailboxes status + cap. The server clamps to the provider ceiling and queues ONE SET_SENDER command. */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { queueSenderChange } from "../src/lib/services/sender-command";
import { actor, createWorld, URL_ } from "./db-kit";

describe.skipIf(!URL_)("queueSenderChange against Postgres", () => {
  let w: Awaited<ReturnType<typeof createWorld>>;
  let id = 0;
  beforeAll(async () => {
    w = await createWorld();
    await w.seed("INSERT INTO organizations (tenant_id, name) VALUES ('agency_self', 'A')");
    id = (await w.seed("INSERT INTO sender_accounts (email, provider, auth_type, sender_credentials_enc, geo_pool, status) VALUES ('t@gmail.example', 'gmail', 'APP_PASSWORD', 'gAAAAAx', 'US', 'INCUBATION') RETURNING id")).rows[0].id;
  });
  afterAll(async () => { await w?.drop(); });
  const queued = async () => (await w.seed("SELECT payload_json FROM dashboard_commands WHERE command = 'SET_SENDER' ORDER BY id DESC")).rows;

  it("clamps the cap to the free-Gmail ceiling (15) before queueing, and audits ids and codes only", async () => {
    expect((await queueSenderChange(actor(), Number(id), "ACTIVE", 500)).code).toBe("QUEUED");
    expect((await queued())[0].payload_json).toEqual({ sender_id: Number(id), status: "ACTIVE", cap: 15, actor: "owner@example.com" });
    const audit = (await w.seed("SELECT target_id, metadata_json FROM admin_audit_log WHERE action = 'SET_SENDER'")).rows[0];
    expect(audit.target_id).toBe(String(id));
    expect(JSON.stringify(audit.metadata_json)).not.toContain("gmail");
  });
  it("refuses bad status, bad cap, unknown sender and engine-owned status without queueing", async () => {
    const before = (await queued()).length;
    expect((await queueSenderChange(actor(), Number(id), "PAUSED", null)).code).toBe("BAD_STATUS");
    expect((await queueSenderChange(actor(), Number(id), null, -2)).code).toBe("BAD_CAP");
    expect((await queueSenderChange(actor(), Number(id), null, null)).code).toBe("NO_CHANGE");
    expect((await queueSenderChange(actor(), 987654, "ACTIVE", null)).code).toBe("NOT_FOUND");
    await w.seed("UPDATE sender_accounts SET status = 'AUTH_PAUSED' WHERE id = $1", [id]);
    expect((await queueSenderChange(actor(), Number(id), "ACTIVE", 5)).code).toBe("ENGINE_OWNED");
    expect((await queued()).length).toBe(before);
  });
});
