/** Mailbox report card data (PR #26). One job: per-mailbox placement, queue, rescue, reply and event numbers in ONE read-only tx. */
import { withTenant } from "../db/tx";

const num = (v: unknown): number => Number(v) || 0;

export async function loadFleetDetail(tenant: string) {
  return withTenant(tenant, async (c) => {
    const q = async (sql: string) => (await c.query(sql)).rows;
    const byId = <T extends { sender_id: unknown }>(rows: T[]) => new Map(rows.map((r) => [num(r.sender_id), r]));
    const place = byId(await q("SELECT sender_id, count(*)::int AS checks, coalesce(extract(epoch FROM max(tested_at_utc) - min(tested_at_utc)) / 86400, 0)::float AS span, count(*) FILTER (WHERE placement = 'SPAM')::int AS spam, count(*) FILTER (WHERE rescued)::int AS rescues, max(tested_at_utc) AS last_check FROM seed_placement_logs GROUP BY 1"));
    const recent = byId(await q("SELECT sender_id, round(100.0 * count(*) FILTER (WHERE placement = 'PRIMARY') / count(*), 1)::float AS inbox FROM (SELECT sender_id, placement, row_number() OVER (PARTITION BY sender_id ORDER BY tested_at_utc DESC, id DESC) AS rn FROM seed_placement_logs) t WHERE rn <= 20 GROUP BY 1"));
    const sent = byId(await q("SELECT sender_id, count(*)::int AS total FROM outreach_messages WHERE status IN ('SENT', 'BOUNCED') GROUP BY 1"));
    const replies = byId(await q("SELECT sender_id, count(*)::int AS n FROM approval_queue WHERE sender_id IS NOT NULL GROUP BY 1"));
    const queue = byId(await q("SELECT replier_sender_id AS sender_id, count(*)::int AS n FROM warmup_reply_queue WHERE sent_at_utc IS NULL GROUP BY 1"));
    const wu = byId(await q("SELECT sender_id, count(*) FILTER (WHERE kind = 'FRESH')::int AS fresh, count(*) FILTER (WHERE kind <> 'FRESH')::int AS replies FROM warmup_sends WHERE utc_date = (now() AT TIME ZONE 'UTC')::date GROUP BY 1"));
    const rescued = byId(await q("SELECT sender_id, coalesce(sum(n), 0)::int AS n FROM ops_events WHERE kind = 'spam_rescued' AND sender_id IS NOT NULL AND created_at_utc >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC' GROUP BY 1"));
    const ai = await q("SELECT ref, mode FROM ai_reply_settings WHERE level = 'MAILBOX'");
    const warm = byId(await q("SELECT id AS sender_id, last_warmup_utc_date::text AS last FROM v_live_senders"));
    const events = await q("SELECT sender_id, kind AS what, n, created_at_utc AS at FROM ops_events WHERE sender_id IS NOT NULL ORDER BY id DESC LIMIT 300");
    const audits = await q("SELECT target_id AS sender_id, action AS what, 0 AS n, created_at_utc AS at FROM admin_audit_log WHERE target_id ~ '^[0-9]+$' ORDER BY id DESC LIMIT 300");
    const merged = [...events, ...audits].sort((a, b) => +new Date(b.at) - +new Date(a.at));
    return (raw: number | string) => {
      const id = num(raw);                                   // pg returns BIGINT ids as strings: compare as numbers
      const p: any = place.get(id) ?? {};
      const total = num((sent.get(id) as any)?.total);
      return {
        checks: num(p.checks), spanDays: num(p.span), spam: num(p.spam), rescues: num(p.rescues), lastCheck: (p.last_check as string) ?? null,
        inboxPct: recent.has(id) ? num((recent.get(id) as any).inbox) : null,
        spamPct: num(p.checks) ? Math.round((1000 * num(p.spam)) / num(p.checks)) / 10 : null,
        totalSent: total, replyPct: total ? Math.round((1000 * num((replies.get(id) as any)?.n)) / total) / 10 : 0,
        ai: (ai.find((r) => r.ref === String(id))?.mode ?? "MANUAL") as "AI_AUTO" | "MANUAL",
        wuSent: num((wu.get(id) as any)?.fresh), peerReplies: num((wu.get(id) as any)?.replies), rescuesToday: num((rescued.get(id) as any)?.n),
        queued: num((queue.get(id) as any)?.n), lastWarmup: ((warm.get(id) as any)?.last as string) ?? null,
        events: merged.filter((e) => num(e.sender_id) === id).slice(0, 10).map((e) => ({ what: String(e.what), n: num(e.n), at: e.at as string })),
      };
    };
  }, true);
}
