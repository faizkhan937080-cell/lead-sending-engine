/** PR #31: Copy Studio linter, preview, fleet summary and (with a database) template saves, audit and the command-center query. */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { issues, lint, SPAM_WORDS } from "../src/lib/copy-lint";
import { fill, meter, preview, words } from "../src/lib/copy-preview";
import { summarize } from "../src/lib/fleet-summary";
import { loadCommand } from "../src/lib/queries/command";
import { loadStudio } from "../src/lib/queries/copy-studio";
import { deleteTemplate, saveTemplate, setAngleEnabled, setTemplateEnabled } from "../src/lib/services/copy-studio";
import { createWorld, actor, URL_ } from "./db-kit";

describe("lint", () => {
  it("accepts clean spintax and known placeholders", () => {
    expect(lint("%observation%. {Quick note|A note} on %offer% for %company%.").ok).toBe(true);
  });
  it("flags spam words, unknown placeholders, broken braces, links, emoji and exclamation marks", () => {
    const l = lint("Act now, it is FREE! %nope% {a|b http://x.com");
    expect(l.spam).toEqual(["act now", "free"]);
    expect(l.badPlaceholders).toEqual(["nope"]);
    expect(l.bracesOk).toBe(false);
    expect(l.ok).toBe(false);
    expect(issues(l).length).toBeGreaterThanOrEqual(5);
  });
  it("does not flag words that only contain a spam word", () => {
    expect(lint("a freeway and a prizefighter").spam).toEqual([]);
    expect(SPAM_WORDS).toContain("act now");
  });
});

describe("preview and meter", () => {
  it("fills placeholders and picks the first spintax option", () => {
    expect(fill("{Hello|Hi} %company%")).toBe("Hello Acme");
    expect(preview("email1", "%ask%")).toContain("Hi Jane,");
  });
  it("grades the length against 45-80 and the guard limit", () => {
    expect(meter("email1", 60)?.level).toBe("ok");
    expect(meter("email1", 46)?.level).toBe("warn");
    expect(meter("email1", 20)?.level).toBe("fail");
    expect(meter("subject", 3)).toBeNull();
    expect(words(" a  b\nc ")).toBe(3);
  });
});

describe("fleet summary", () => {
  const row = (o: object) => ({ id: 1, email: "x", status: "WARMUP", warmupDay: 5, checks: 2, spanDays: 1, inboxPct: 90, spamPct: 0, bouncePct: 0, daily_sent_utc: 3, cap: 10, ...o });
  it("counts stages, averages and finds the next to graduate", () => {
    const s = summarize([row({ id: 1 }), row({ id: 2, warmupDay: 12, checks: 9 }), row({ id: 3, status: "ACTIVE" }), row({ id: 4, status: "AUTH_PAUSED" })] as any);
    expect(s.stages.WARMUP).toBe(2); expect(s.stages.ACTIVE).toBe(1); expect(s.stages.AUTH_PAUSED).toBe(1);
    expect(s.next).toEqual({ id: 2, days: 12, checks: 9 });
    expect(s.capacityPct).toBe(30);
  });
  it("handles an empty fleet", () => { expect(summarize([]).next).toBeNull(); });
});

describe.skipIf(!URL_)("studio with a database", () => {
  let w: Awaited<ReturnType<typeof createWorld>>;
  beforeAll(async () => { w = await createWorld(); await w.seed("INSERT INTO copy_angles (tenant_id, angle_key, label) VALUES ('agency_self', 'speed', 'Speed') ON CONFLICT DO NOTHING"); });
  afterAll(async () => { await w.drop(); });
  const a = actor();

  it("adds, edits, toggles and deletes a template, with audit rows that hold no text", async () => {
    expect((await saveTemplate(a, null, "speed", "email1", "%observation%. Plain studio line for %company%.")).code).toBe("SAVED");
    const id = Number((await loadStudio("agency_self")).templates.find((t) => t.body.startsWith("%observation%. Plain studio"))?.id);
    expect(id).toBeGreaterThan(0);
    expect((await saveTemplate(a, id, "speed", "email1", "%offer% for %company%.")).code).toBe("SAVED");
    expect((await setTemplateEnabled(a, id, false)).code).toBe("DISABLED");
    expect((await setAngleEnabled(a, "speed", false)).code).toBe("DISABLED");
    expect((await deleteTemplate(a, id)).code).toBe("DELETED");
    const audit = (await w.seed("SELECT action, metadata_json::text AS m FROM admin_audit_log WHERE action LIKE 'COPY%'")).rows;
    expect(audit.length).toBe(5);
    expect(audit.some((r: any) => /company|studio/i.test(r.m))).toBe(false);
  });
  it("refuses a template that breaks the L6 rules or has a bad key or kind", async () => {
    expect((await saveTemplate(a, null, "speed", "email1", "Act now! %zzz%")).code).toBe("FAILS_L6_CHECK");
    expect((await saveTemplate(a, null, "Bad Key", "email1", "ok text")).code).toBe("BAD_INPUT");
    expect((await saveTemplate(a, null, "speed", "nonsense", "ok text")).code).toBe("BAD_INPUT");
    expect((await saveTemplate(a, null, "ghost", "email1", "ok text")).code).toBe("NOT_FOUND");
  });
  it("is tenant isolated", async () => {
    expect((await loadStudio("other_tenant")).templates).toEqual([]);
  });
  it("the command center query returns a funnel, sends, fleet summary and a feed", async () => {
    const c = await loadCommand("agency_self");
    expect(c.funnel[0][0]).toBe("Total");
    expect(c.funnel.map((f) => f[0])).toContain("COUNTRY_BLOCKED");
    expect(c.sends.today.e1).toBe(0);
    expect(c.fleet.total).toBe(0);
    expect(c.feed.some((f) => f.text.startsWith("Change: copy"))).toBe(true);
  });
});
