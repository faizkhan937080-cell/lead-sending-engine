/** Screen 1: Command Center + Live Speed + Diagnostics (DS1, SD7, SD8, SD9, SD18, SD19). */
import { Dropdown } from "@/components/Dropdown";
import { Bars } from "@/components/Bars";
import { BackupStatus } from "@/components/BackupStatus";
import { AngleBoard } from "@/components/AngleBoard";
import { ActivityFeed } from "@/components/ActivityFeed";
import { FleetSummary } from "@/components/FleetSummary";
import { FunnelCard } from "@/components/FunnelCard";
import { HealthChecks } from "@/components/HealthChecks";
import { MoatCard } from "@/components/MoatCard";
import { MasterBar } from "@/components/MasterBar";
import { RiskShield } from "@/components/RiskShield";
import { KillSwitch } from "@/components/KillSwitch";
import { KpiStrip } from "@/components/KpiStrip";
import { OpsFeed } from "@/components/OpsFeed";
import { SyncNow } from "@/components/SyncNow";
import { TrendBars } from "@/components/TrendBars";
import { Card, Chip, Page, Stat, when } from "@/components/ui";
import { currentActor } from "@/lib/auth/current";
import { loadBackups } from "@/lib/queries/backup";
import { loadAnalytics } from "@/lib/queries/analytics";
import { loadOps } from "@/lib/queries/ops";
import { loadCommand } from "@/lib/queries/command";
import { loadOverview } from "@/lib/queries/overview";
import { loadMoat } from "@/lib/queries/ml-moat";
import { loadNtfy } from "@/lib/queries/ntfy-status";
import { loadRisks } from "@/lib/queries/risk";

export default async function CommandCenter() {
  const { tenant } = await currentActor();
  const [o, a, ops, backups, cc, ntfy, moat, risks] = await Promise.all([loadOverview(tenant), loadAnalytics(tenant), loadOps(tenant), loadBackups(tenant), loadCommand(tenant), loadNtfy(tenant), loadMoat(tenant).catch(() => null), loadRisks(tenant).catch(() => null)]);
  const m = o.metrics;
  const cap = ((m.mailboxes ?? []) as { daily_cap: number }[]).reduce((a, b) => a + (b.daily_cap || 0), 0);
  const eta = m.eta_completion_ist ? String(m.eta_completion_ist) : "n/a";
  return (
    <Page title="Command Center" sub={`Numbers as of ${when(o.rolledUpAt)}. Press Refresh to reload.`}
      controls={<Dropdown label="Go to" items={[{ label: "Mailboxes", href: "/fleet" }, { label: "Replies", href: "/inbox" }, { label: "Copy Studio", href: "/copy" }, { label: "Pipeline", href: "/crm" }, { label: "Records", href: "/records" }]} />}>
      <MasterBar flags={o.flags} ntfy={ntfy.connected} backups={backups} />
      <FunnelCard funnel={cc.funnel} today={cc.sends.today} all={cc.sends.all} capacityPct={cc.fleet.capacityPct} />
      {risks && <RiskShield alerts={risks} />}
      <HealthChecks checks={o.checks} checkedAt={cc.checkedAt} />
      <div className="grid gap-3 lg:grid-cols-2">
        <Card title="Fleet health summary"><FleetSummary f={cc.fleet} /></Card>
        <Card title="Live activity (last 20)"><ActivityFeed feed={cc.feed} /></Card>
      </div>
      {moat && <Card title="Data Learning & Moat"><MoatCard m={moat} /></Card>}
      <KpiStrip k={a.kpi} />
      <div className="grid gap-3 sm:grid-cols-3">
        <Card title="Sending"><KillSwitch enabled={Boolean(o.flags.GLOBAL_SEND_ENABLED)} />
          <div className="mt-3 flex flex-wrap gap-2">
            <Chip tone={o.flags.DRY_RUN ? "warn" : "ok"}>{o.flags.DRY_RUN ? "DRY_RUN on" : "DRY_RUN off"}</Chip>
            <Chip tone={o.flags.APPROVAL_MODE ? "ok" : "warn"}>{o.flags.APPROVAL_MODE ? "APPROVAL_MODE on" : "APPROVAL_MODE off"}</Chip>
          </div>
        </Card>
        <Card title="Extraction Sync" aside={<SyncNow />}>
          <p className="text-sm">Last sync: <span className="font-medium">{when(o.syncedAt)}</span></p>
          <p className="mt-1 text-xs text-mute">Leads still due: {m.leads_still_due ?? 0}</p>
        </Card>
        <Card title="Inbox and pipeline"><p className="text-sm"><span className="text-2xl font-semibold">{o.unread}</span> unread replies</p>
          <div className="mt-2 flex flex-wrap gap-1.5">{o.crm.length ? o.crm.map((r) => <Chip key={r.stage}>{r.stage.replace("_", " ")} {r.n}</Chip>) : <span className="text-xs text-mute">No deals yet</span>}</div>
        </Card>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Last 60 minutes" value={m.emails_sent_last_60m ?? 0} hint="emails sent" />
        <Stat label="Average gap" value={m.avg_gap_seconds ? `${Math.round(Number(m.avg_gap_seconds) / 60)} min` : "n/a"} hint="between sends" />
        <Stat label="Today vs cap" value={`${m.emails_sent_today ?? 0} / ${cap}`} hint="all mailboxes" />
        <Stat label="All-time sent" value={o.allTimeSent} hint={`ETA ${eta} IST`} />
      </div>
      <div className="grid gap-3 lg:grid-cols-2">
        <Card title="Sending and replies trend"><TrendBars days={a.days} /></Card>
        <Card title="Copy Brain angle leaderboard"><AngleBoard angles={a.angles} /></Card>
      </div>
      <Card title="Live operations and cron heartbeat"><OpsFeed runs={ops.runs} log={ops.log} /></Card>
      <Card title="Backup status"><BackupStatus runs={backups} /></Card>
      <div className="grid gap-3 lg:grid-cols-2">
        <Card title="Country split (last 14 days)">
          <div className="grid grid-cols-3 gap-2">
            {["US", "IN", "UK"].map((k) => {
              const r = o.countries.find((x) => x.country === k) ?? { sent: 0, bounced: 0, replied: 0 };
              return (
                <div key={k} className="rounded-xl bg-sub p-3 text-center">
                  <div className="text-xs font-medium text-mute">{k}</div>
                  <div className="text-lg font-semibold">{r.sent}</div>
                  <div className="text-xs text-mute">bounce {r.sent ? ((100 * r.bounced) / r.sent).toFixed(1) : "0.0"}%</div>
                  <div className="text-xs text-mute">replies {r.replied}</div>
                </div>
              );
            })}
          </div>
        </Card>
        <Card title="Industry targeting"><Bars data={(m.industry_breakdown ?? {}) as Record<string, number>} /></Card>
      </div>
    </Page>
  );
}
