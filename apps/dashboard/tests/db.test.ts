/** Real-database tests (RLS on, non-superuser role). Skipped without TEST_DATABASE_URL. */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { ensureUser } from "../src/lib/auth/admin-lock";
import { writeAudit } from "../src/lib/db/audit";
import { withTenant } from "../src/lib/db/tx";
import { loadFleet, SAFE_COLUMNS } from "../src/lib/queries/fleet";
import { addSenderFlow } from "../src/lib/services/add-sender-flow";
import * as inbox from "../src/lib/services/inbox";
import * as people from "../src/lib/services/inbox-people";
import { runMutation } from "../src/lib/services/outcome";
import { setLimit, pauseResume } from "../src/lib/services/senders";
import { createWorld, actor, URL_ } from "./db-kit";

const A = actor();
const KEY = "ZmFrZS1mZXJuZXQta2V5LWZvci10ZXN0cy0xMjM0NTY3OA==";
let w: Awaited<ReturnType<typeof createWorld>>;
const count = async (sql: string) => Number((await w.seed(sql)).rows[0].n);

describe.skipIf(!URL_)("dashboard against Postgres", () => {
  beforeAll(async () => {
    w = await createWorld();
    await w.seed("INSERT INTO organizations (tenant_id, name) VALUES ('agency_self', 'A'), ('other', 'B')");
    await w.seed("INSERT INTO leads (tenant_id, email_lower, full_name, status) VALUES ('agency_self', 'p1@co1.example', 'P One', 'REPLIED'), ('other', 'q@co2.example', 'Q', 'NEW')");
    await w.seed("INSERT INTO sender_accounts (tenant_id, email, provider, auth_type, sender_credentials_enc, geo_pool, status, daily_limit) VALUES ('agency_self', 's1@gmail.com', 'gmail', 'APP_PASSWORD', 'gAAAAAsecret', 'US', 'ACTIVE', 15)");
  });
  afterAll(async () => { await w?.drop(); });

  it("A5: a tenant sees only its own rows", async () => {
    expect((await withTenant("agency_self", (c) => c.query("SELECT email_lower FROM leads"), true)).rows).toHaveLength(1);
    expect((await withTenant("other", (c) => c.query("SELECT email_lower FROM leads"), true)).rows[0].email_lower).toBe("q@co2.example");
    await expect(withTenant("Bad Tenant;", async () => 1)).rejects.toThrow("invalid tenant id");
  });

  it("DS2: every mutation writes its audit row in the same transaction, and a failure rolls both back", async () => {
    const before = await count("SELECT count(*) AS n FROM admin_audit_log");
    await runMutation(A, "TEST_ACTION", "7", async () => ({ code: "DONE", meta: { email: "x@y.com", count: 2 } }));
    const row = (await w.seed("SELECT actor_email, action, target_id, metadata_json FROM admin_audit_log ORDER BY id DESC LIMIT 1")).rows[0];
    expect(row).toMatchObject({ actor_email: "owner@example.com", action: "TEST_ACTION", target_id: "7", metadata_json: { result: "DONE", count: 2 } });
    await expect(runMutation(A, "BOOM", null, async (c) => { await c.query("UPDATE leads SET status = 'X'"); throw new Error("no"); })).rejects.toThrow();
    expect(await count("SELECT count(*) AS n FROM admin_audit_log")).toBe(before + 1);
    expect(await count("SELECT count(*) AS n FROM leads WHERE status = 'X'")).toBe(0);
  });

  it("DS2: the audit log is append-only", async () => {
    await expect(withTenant("agency_self", (c) => c.query("UPDATE admin_audit_log SET action = 'x'"))).rejects.toThrow();
    await expect(withTenant("agency_self", (c) => c.query("DELETE FROM admin_audit_log"))).rejects.toThrow();
  });

  it("OS4: first login claims SUPER_ADMIN, a stranger is refused, the owner stays in", async () => {
    expect(await withTenant("agency_self", (c) => ensureUser(c, "agency_self", "first@x.com"))).toBe("SUPER_ADMIN");
    await expect(withTenant("agency_self", (c) => ensureUser(c, "agency_self", "late@x.com"))).rejects.toMatchObject({ status: 403 });
    expect(await withTenant("agency_self", (c) => ensureUser(c, "agency_self", "first@x.com"))).toBe("SUPER_ADMIN");
    expect(await count("SELECT count(*) AS n FROM admin_audit_log WHERE action = 'ADMIN_LOCK_CLAIMED'")).toBe(1);
  });

  it("SD2: Approve & Send is queued once; stale and disabled cases queue nothing", async () => {
    await w.seed("INSERT INTO approval_queue (tenant_id, lead_id, sender_id, latest_msg_id, from_email, intent_class, status) SELECT 'agency_self', l.id, s.id, '<m1@x>', 'p1@co1.example', 'POSITIVE', 'PENDING' FROM leads l, sender_accounts s WHERE l.tenant_id = 'agency_self' LIMIT 1");
    const id = Number((await w.seed("SELECT id AS n FROM approval_queue LIMIT 1")).rows[0].n);
    const send = (msg: string) => runMutation(A, "APPROVE_SEND", String(id), (c) => inbox.approveSend(c, A, id, msg));
    expect((await send("<m1@x>")).code).toBe("SENDING_DISABLED");
    await w.seed("UPDATE system_config SET value = 'true' WHERE key = 'GLOBAL_SEND_ENABLED'");
    expect((await send("<old@x>")).code).toBe("ALREADY_DONE_OR_STALE");
    expect((await send("<m1@x>")).code).toBe("QUEUED");
    expect((await send("<m1@x>")).code).toBe("ALREADY_QUEUED");
    expect(await count("SELECT count(*) AS n FROM dashboard_commands WHERE command = 'APPROVE_SEND'")).toBe(1);
  });

  it("SD3: the limit can be lowered, never raised, and pause/resume only moves ACTIVE <-> STANDBY", async () => {
    const id = Number((await w.seed("SELECT id AS n FROM sender_accounts LIMIT 1")).rows[0].n);
    expect((await withTenant("agency_self", (c) => setLimit(c, id, 10))).code).toBe("LIMIT_SET");
    expect((await withTenant("agency_self", (c) => setLimit(c, id, 15))).code).toBe("LIMIT_CAN_ONLY_LOWER");
    expect((await withTenant("agency_self", (c) => setLimit(c, id, 999))).code).toBe("LIMIT_CAN_ONLY_LOWER");
    expect(await count("SELECT daily_limit AS n FROM sender_accounts")).toBe(10);
    expect((await withTenant("agency_self", (c) => pauseResume(c, id, true))).code).toBe("PAUSED");
    expect((await withTenant("agency_self", (c) => pauseResume(c, id, true))).code).toBe("NOT_ALLOWED");
    expect((await withTenant("agency_self", (c) => pauseResume(c, id, false))).code).toBe("RESUMED");
  });

  it("SD4: the fleet read never carries the credential column", async () => {
    expect(SAFE_COLUMNS).not.toMatch(/credentials/);
    const rows = await loadFleet("agency_self");
    expect(rows.length).toBeGreaterThan(0);
    expect(JSON.stringify(rows)).not.toMatch(/credentials|gAAAAA/);
  });

  it("SD4/DS3: a failed login or DNS check saves nothing; a passed one saves only a Fernet token", async () => {
    const input = { email: "New@Acme.example", provider: "google_workspace", geoPool: "US", displayName: "N", password: "abcd efgh ijkl mnop" };
    const before = await count("SELECT count(*) AS n FROM sender_accounts");
    expect((await addSenderFlow(A, input, async () => "SMTP_FAILED")).code).toBe("SMTP_FAILED");
    expect(await count("SELECT count(*) AS n FROM sender_accounts")).toBe(before);
    process.env.FERNET_MASTER_KEY = Buffer.alloc(32, 7).toString("base64url");
    expect((await addSenderFlow(A, input, async () => null)).code).toBe("SENDER_ADDED");
    const row = (await w.seed("SELECT sender_credentials_enc AS t, status, daily_limit FROM sender_accounts WHERE email = 'new@acme.example'")).rows[0];
    expect(row.t.startsWith("gAAAAA")).toBe(true);
    expect(row.t).not.toContain("abcd");
    expect(row).toMatchObject({ status: "INCUBATION", daily_limit: 0 });
    expect(await count("SELECT count(*) AS n FROM admin_audit_log WHERE action = 'ADD_SENDER'")).toBe(2);
  });

  it("SD9/N1: Mark DNC suppresses at once and queues the sheet sync; Forget stops sends and queues erasure by id", async () => {
    const it = (await w.seed("SELECT id, lead_id FROM approval_queue LIMIT 1")).rows[0];
    expect((await withTenant("agency_self", (c) => people.markDnc(c, A, it.id))).code).toBe("DNC_MARKED");
    expect(await count("SELECT count(*) AS n FROM suppression_list WHERE email_lower = 'p1@co1.example'")).toBe(1);
    expect(await count("SELECT count(*) AS n FROM leads WHERE status = 'UNSUBSCRIBED'")).toBe(1);
    expect(await count("SELECT count(*) AS n FROM dashboard_commands WHERE command = 'REVERSE_DNC'")).toBe(1);
    expect((await withTenant("agency_self", (c) => people.forgetLead(c, A, it.lead_id))).code).toBe("ERASURE_QUEUED");
    expect((await w.seed("SELECT payload_json FROM dashboard_commands WHERE command = 'ERASE_LEAD'")).rows[0].payload_json).toEqual({ lead_id: it.lead_id });
  });

  it("writeAudit stores no PII even when handed some", async () => {
    await withTenant("agency_self", (c) => writeAudit(c, A, "PII_TEST", null, { email: "a@b.com", reply: "x", note: "a@b.com" }));
    const meta = (await w.seed("SELECT metadata_json FROM admin_audit_log WHERE action = 'PII_TEST'")).rows[0].metadata_json;
    expect(JSON.stringify(meta)).not.toContain("@");
  });
});
void KEY;
