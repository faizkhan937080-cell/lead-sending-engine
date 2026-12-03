/** Copilot live snapshot (PR #33). One job: ONE read-only look at the system as numbers and labels. No lead email, no reply text, no password, no URL. */
import { withTenant } from "../db/tx";
import { graduation, healthScore, stageText, type Health } from "../health";
import { loadBackups, nextBackupIn } from "../queries/backup";
import { loadCommand } from "../queries/command";
import { loadStudio } from "../queries/copy-studio";
import { loadFleet } from "../queries/fleet";
import { loadFleetDetail } from "../queries/fleet-detail";
import { loadNtfy } from "../queries/ntfy-status";
import { loadOverview } from "../queries/overview";
import { handleOf, scrub } from "./scrub";

export async function loadSnapshot(tenant: string) {
  const [o, cc, backups, ntfy, studio, fleet, detail] = await Promise.all([loadOverview(tenant), loadCommand(tenant), loadBackups(tenant), loadNtfy(tenant), loadStudio(tenant), loadFleet(tenant), loadFleetDetail(tenant)]);
  const sla = await withTenant(tenant, async (c) => (await c.query(
    "SELECT count(*)::int AS pending, count(*) FILTER (WHERE created_at < now() - interval '30 minutes')::int AS over_30m FROM approval_queue WHERE status = 'PENDING' AND archived_at_utc IS NULL")).rows[0] ?? {}, true).catch(() => ({}));
  const last = backups.find((b) => b.status === "OK");
  const next = last ? nextBackupIn(last.created_at_utc) : null;
  return {
    at: new Date().toISOString(),
    flags: o.flags,
    checks: o.checks.map((c) => ({ check: c.label, level: c.level, detail: scrub(c.detail) })),
    backup: last ? { last_utc: last.created_at_utc, verified: last.verified, next_in_hours: next ? next.hours + next.minutes / 60 : null } : null,
    ntfy: { connected: ntfy.connected },
    leads: Object.fromEntries(cc.funnel),
    sends: cc.sends,
    replies: sla,
    fleet: fleet.map((s: any) => {
      const d = detail(s.id);
      const h: Health = { status: s.status, warmupDay: s.warmup_day, checks: d.checks, spanDays: d.spanDays, inboxPct: d.inboxPct, bouncePct: s.bouncePct, spamPct: d.spamPct };
      const g = graduation(h);
      return { mailbox: handleOf(s.email), stage: stageText(h), status: s.status, warmup_day: s.warmup_day, health: healthScore(h), inbox_pct: d.inboxPct, spam_pct: d.spamPct, bounce_pct: s.bouncePct,
        sent_today: s.daily_sent_utc, daily_cap: s.cap, graduation: { passed: g.passed, still_needed: g.reasons.map(scrub) } };
    }),
    copy_angles: studio.angles.map((a) => ({ angle: a.angle_key, enabled: a.enabled, sent: a.sent, replies: a.replies, positive_pct: a.positivePct })),
    recent_events: cc.feed.slice(0, 15).map((e) => ({ at: e.at, event: scrub(e.text) })),
  };
}
export type Snapshot = Awaited<ReturnType<typeof loadSnapshot>>;
