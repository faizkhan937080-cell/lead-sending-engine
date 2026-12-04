/** Home analytics (PR #26). One job: the KPI strip, the 30-day trend and the angle leaderboard, in ONE read-only tx. */
import { withTenant } from "../db/tx";

const num = (v: unknown): number => Number(v) || 0;
const one = async (c: any, sql: string) => (await c.query(sql)).rows[0] ?? {};

export type Day = { day: string; sent: number; replies: number };

/** Fills every day of the last `days` (UTC) so a quiet day shows as zero, not as a gap. */
export function fillDays(rows: { day: string; sent: number; replies: number }[], days: number, today = new Date()): Day[] {
  const by = new Map(rows.map((r) => [r.day, r]));
  return Array.from({ length: days }, (_, i) => {
    const d = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate() - (days - 1 - i)));
    const key = d.toISOString().slice(0, 10);
    return { day: key, sent: by.get(key)?.sent ?? 0, replies: by.get(key)?.replies ?? 0 };
  });
}

export async function loadAnalytics(tenant: string) {
  return withTenant(tenant, async (c) => {
    const s = await one(c, "SELECT count(*) FILTER (WHERE sent_at_utc >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC')::int AS today, " +
      "count(*) FILTER (WHERE touch_number = 1)::int AS email1, count(*) FILTER (WHERE touch_number > 1)::int AS followups, " +
      "count(*) FILTER (WHERE status = 'BOUNCED' AND sent_at_utc > now() - interval '14 days')::int AS bounced14, " +
      "count(*) FILTER (WHERE sent_at_utc > now() - interval '14 days')::int AS sent14 FROM outreach_messages WHERE status IN ('SENT', 'BOUNCED')");
    const r = await one(c, "SELECT count(*)::int AS total, count(*) FILTER (WHERE intent_class IN ('POSITIVE', 'REFERRAL_HOT'))::int AS positive FROM approval_queue");
    const w = await one(c, "SELECT count(*) FILTER (WHERE kind = 'FRESH')::int AS fresh, count(*) FILTER (WHERE kind <> 'FRESH')::int AS peer FROM warmup_sends WHERE utc_date = (now() AT TIME ZONE 'UTC')::date");
    const p = await one(c, "SELECT count(*)::int AS n, count(*) FILTER (WHERE placement = 'SPAM')::int AS spam FROM seed_placement_logs WHERE tested_at_utc > now() - interval '14 days'");
    const sent = (await c.query("SELECT sent_at_utc::date::text AS day, count(*)::int AS n FROM outreach_messages WHERE status IN ('SENT', 'BOUNCED') AND sent_at_utc > now() - interval '30 days' GROUP BY 1")).rows;
    const reps = (await c.query("SELECT created_at::date::text AS day, count(*)::int AS n FROM approval_queue WHERE created_at > now() - interval '30 days' GROUP BY 1")).rows;
    const keys = new Set([...sent.map((x) => x.day), ...reps.map((x) => x.day)]);
    const rows = [...keys].map((day) => ({ day, sent: num(sent.find((x) => x.day === day)?.n), replies: num(reps.find((x) => x.day === day)?.n) }));
    const angles = (await c.query("SELECT angle_id, sum(sent_count)::int AS sent, sum(positive_replies)::int AS positive, sum(pipeline_usd)::float AS pipeline FROM copy_brain_stats GROUP BY angle_id ORDER BY sum(pipeline_usd) DESC, sum(positive_replies) DESC LIMIT 8")).rows;
    return {
      kpi: {
        sentToday: num(s.today), warmupToday: num(w.fresh), peerToday: num(w.peer), email1: num(s.email1), followups: num(s.followups), replies: num(r.total), positive: num(r.positive),
        bouncePct: num(s.sent14) ? Math.round((1000 * num(s.bounced14)) / num(s.sent14)) / 10 : 0,
        spamPct: num(p.n) ? Math.round((1000 * num(p.spam)) / num(p.n)) / 10 : null,
      },
      days: fillDays(rows, 30),
      angles: angles.map((a) => ({ ...a, positivePct: num(a.sent) ? Math.round((1000 * num(a.positive)) / num(a.sent)) / 10 : 0 })),
    };
  }, true);
}
