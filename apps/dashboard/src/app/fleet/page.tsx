/** Screen 3: Mailbox Fleet, Incubation and 14-Day Spam Health (SD3, SD4, SD14, DS3). */
import { AddSenderModal } from "@/components/AddSenderModal";
import { BulkAddMailboxes } from "@/components/BulkAddMailboxes";
import { Spark } from "@/components/Bars";
import { SenderControls } from "@/components/SenderControls";
import { SenderStatusControl } from "@/components/SenderStatusControl";
import { Card, Chip, Empty, Page } from "@/components/ui";
import { currentActor } from "@/lib/auth/current";
import { dnsFor } from "@/lib/mail/dns-cache";
import { loadFleet } from "@/lib/queries/fleet";
import { statusLabel, statusTone } from "@/lib/status";

export const maxDuration = 60;

export default async function Fleet() {
  const { tenant } = await currentActor();
  const fleet = await loadFleet(tenant);
  const dns = await dnsFor(fleet.map((s) => s.domain));
  return (
    <Page title="Mailboxes" sub="Sent today against the daily cap, 14-day inbox placement, bounce rate and DNS health.">
      <div><AddSenderModal /></div>
      <BulkAddMailboxes />
      {!fleet.length && <Empty>No mailboxes yet. Add the first one.</Empty>}
      <div className="grid grid-cols-[minmax(0,1fr)] gap-3 md:grid-cols-2">
        {fleet.map((s) => (
          <Card key={s.id}>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0"><div className="truncate text-sm font-semibold">{s.email}</div><div className="text-xs text-mute">{s.provider} / pool {s.geo_pool}</div></div>
              <Chip tone={statusTone(s.status)}>{statusLabel(s.status, s.warmup_day)}</Chip>
            </div>
            <dl className="mt-3 grid grid-cols-3 gap-2 text-center">
              <div className="rounded-lg bg-white/60 p-2"><dt className="text-xs text-mute">Today</dt><dd className="text-sm font-semibold">{s.daily_sent_utc} / {s.cap}</dd></div>
              <div className="rounded-lg bg-white/60 p-2"><dt className="text-xs text-mute">Bounce 14d</dt><dd className={`text-sm font-semibold ${s.bouncePct >= 2 ? "text-red" : ""}`}>{s.bouncePct}%</dd></div>
              <div className="rounded-lg bg-white/60 p-2"><dt className="text-xs text-mute">Inbox 14d</dt><dd><Spark values={s.trend} /></dd></div>
            </dl>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {(dns[s.domain] ?? []).map((c) => <Chip key={c.name} tone={c.status === "OK" ? "ok" : c.status === "FAIL" ? "fail" : "warn"}>{c.name.toUpperCase().replace("_DBL", "")}</Chip>)}
              {!dns[s.domain] && <span className="text-xs text-mute">DNS: free Gmail domain</span>}
            </div>
            <div className="mt-3"><SenderControls id={s.id} status={s.status} limit={s.daily_limit} ceiling={s.ceiling} /></div>
            <div className="mt-3"><SenderStatusControl id={s.id} status={s.status} limit={s.daily_limit} ceiling={s.ceiling} /></div>
          </Card>
        ))}
      </div>
    </Page>
  );
}
