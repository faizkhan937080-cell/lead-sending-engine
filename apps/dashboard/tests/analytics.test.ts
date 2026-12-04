/** PR #26: the home KPIs, the mailbox report card numbers and the event feed, read from a real schema under RLS. */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { loadAnalytics } from "../src/lib/queries/analytics";
import { loadFleetDetail } from "../src/lib/queries/fleet-detail";
import { loadOps } from "../src/lib/queries/ops";
import { createWorld, URL_ } from "./db-kit";

describe.skipIf(!URL_)("PR #26 queries against Postgres", () => {
  let w: Awaited<ReturnType<typeof createWorld>>;
  let sid = 0;
  beforeAll(async () => {
    w = await createWorld();
    await w.seed("INSERT INTO organizations (tenant_id, name) VALUES ('agency_self', 'A')");
    sid = Number((await w.seed("INSERT INTO sender_accounts (email, provider, auth_type, sender_credentials_enc, geo_pool, status, warmup_day) VALUES ('a@gmail.example', 'gmail', 'APP_PASSWORD', 'gAAAAAx', 'US', 'WARMUP', 3) RETURNING id")).rows[0].id);
    for (let i = 0; i < 4; i++) await w.seed("INSERT INTO seed_placement_logs (sender_id, domain, placement, rescued, tested_at_utc) VALUES ($1, 'x.example', $2, $3, now() - ($4 || ' days')::interval)", [sid, i === 0 ? "SPAM" : "PRIMARY", i === 0, String(i * 2)]);
    await w.seed("INSERT INTO ops_events (workflow, kind, sender_id, n) VALUES ('recovery_warmup', 'spam_rescued', $1, 1), ('recovery_warmup', 'warmup_round', NULL, 8)", [sid]);
    await w.seed("INSERT INTO warmup_reply_queue (replier_sender_id, to_email, orig_message_id, orig_subject, reply_after) VALUES ($1, 'b@gmail.example', '<m@x>', 'hi', now())", [sid]);
  });
  afterAll(async () => { await w?.drop(); });

  it("KPI strip: zero sends, spam share from live placement, no crash on empty tables", async () => {
    const a = await loadAnalytics("agency_self");
    expect(a.kpi).toMatchObject({ sentToday: 0, email1: 0, followups: 0, replies: 0, positive: 0, bouncePct: 0, spamPct: 25 });
    expect(a.days).toHaveLength(30);
  });
  it("report card numbers: checks, span, rescues, inbox share of the latest window, reply queue", async () => {
    const d = (await loadFleetDetail("agency_self"))(sid);
    expect(d).toMatchObject({ checks: 4, rescues: 1, spam: 1, inboxPct: 75, queued: 1, totalSent: 0 });
    expect(d.spanDays).toBeGreaterThan(5);
    await w.seed("UPDATE sender_accounts SET last_warmup_utc_date = '2026-12-04' WHERE id = $1", [sid]);
    expect((await loadFleetDetail("agency_self"))(sid).lastWarmup).toBe("2026-12-04");
    expect((await loadFleetDetail("agency_self"))(String(sid)).checks).toBe(4);       // PR #42: BIGINT ids arrive as strings
    expect(d.events.map((e) => e.what)).toContain("spam_rescued");
  });
  it("event feed shows plain numeric lines and still renders when GitHub is not configured", async () => {
    delete process.env.GITHUB_REPO;
    const o = await loadOps("agency_self");
    expect(o.runs).toHaveLength(5);
    expect(o.runs.every((r) => r.status === "unknown" && r.next)).toBe(true);
    expect(o.log.map((l) => l.text)).toContain("Warm-up round completed (8 sent)");
  });
});
