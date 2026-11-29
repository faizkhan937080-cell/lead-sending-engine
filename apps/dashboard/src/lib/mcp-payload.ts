/** AI Agent endpoint payload (OS4). One job: zero-PII live numbers. No names, no addresses, no reply text, ever. */
type Overview = Awaited<ReturnType<typeof import("./queries/overview").loadOverview>>;

export function buildMcpPayload(o: Overview, now = new Date()) {
  const m = o.metrics ?? {};
  const boxes: any[] = m.mailboxes ?? [];
  const byStatus: Record<string, number> = {};
  for (const b of boxes) byStatus[b.status] = (byStatus[b.status] ?? 0) + 1;
  return {
    as_of: now.toISOString(),
    rolled_up_at: o.rolledUpAt,
    sending: { enabled: o.flags.GLOBAL_SEND_ENABLED ?? false, dry_run: o.flags.DRY_RUN ?? true, approval_mode: o.flags.APPROVAL_MODE ?? true },
    kpis: {
      emails_sent_today: m.emails_sent_today ?? 0, emails_sent_last_60m: m.emails_sent_last_60m ?? 0,
      avg_gap_seconds: m.avg_gap_seconds ?? null, leads_still_due: m.leads_still_due ?? 0,
      eta_completion_ist: m.eta_completion_ist ?? null, country_split: m.country_split ?? {},
      industry_breakdown: m.industry_breakdown ?? {},
    },
    diagnostics: o.checks.map((c) => ({ id: c.id, code: c.code, level: c.level })),
    mailboxes: { total: boxes.length, by_status: byStatus, over_bounce_limit: boxes.filter((b) => b.bounce_rate_14d_pct >= 2 && b.sent_14d >= 20).length },
    inbox: { unread: o.unread },
    crm: Object.fromEntries(o.crm.map((r) => [r.stage, r.n])),
    problems: (m.problems ?? []).map((p: any[]) => ({ code: p[0], count: p[1] })),
  };
}
