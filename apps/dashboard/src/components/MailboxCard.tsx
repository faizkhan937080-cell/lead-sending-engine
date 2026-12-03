/** Mailbox report card (PR #26). One job: score, tier, stage and scheduler, with the full telemetry in a drawer. */
import { GraduationMeter } from "@/components/GraduationMeter";
import { SenderControls } from "@/components/SenderControls";
import { SenderStatusControl } from "@/components/SenderStatusControl";
import { Card, Chip, when } from "@/components/ui";
import { healthScore, nextWarmup, rampToday, stageText, tierOf, tierTone, type Health } from "@/lib/health";
import { eventText } from "@/lib/workflows";

type S = { id: number; email: string; provider: string; geo_pool: string; status: string; warmup_day: number; daily_sent_utc: number; cap: number; daily_limit: number; ceiling: number; bouncePct: number };
type D = { checks: number; spanDays: number; inboxPct: number | null; spamPct: number | null; totalSent: number; replyPct: number; queued: number; rescues: number; lastCheck: string | null; lastWarmup: string | null; events: { what: string; n: number; at: string }[] };

type Dns = { name: string; status: string }[];

export function MailboxCard({ s, d, dns }: { s: S; d: D; dns?: Dns }) {
  const h: Health = { status: s.status, warmupDay: s.warmup_day, checks: d.checks, spanDays: d.spanDays, inboxPct: d.inboxPct, bouncePct: s.bouncePct, spamPct: d.spamPct };
  const tier = tierOf(h), next = nextWarmup(s.status, d.lastWarmup);
  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0"><div className="truncate text-sm font-semibold">{s.email}</div><div className="text-xs text-mute">{s.provider} / pool {s.geo_pool}</div></div>
        <div className="flex flex-col items-end gap-1"><Chip tone={tierTone(tier)}>{tier}</Chip><span className="text-xs text-mute">Health {healthScore(h)}/100</span></div>
      </div>
      <p className="mt-2 text-sm font-medium">{stageText(h)}</p>
      <p className="text-xs text-mute">Last warm-up {d.lastWarmup ?? "n/a"} · Next {next ? when(next) : "paused"} · Ramp {rampToday(s.warmup_day)} peer mails/day · Reply queue {d.queued} · Rescues {d.rescues}</p>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {(dns ?? []).map((c) => <Chip key={c.name} tone={c.status === "OK" ? "ok" : c.status === "FAIL" ? "fail" : "warn"}>{c.name.toUpperCase().replace("_DBL", "")}</Chip>)}
        {!dns && <span className="text-xs text-mute">DNS: free Gmail domain</span>}
      </div>
      <details className="mt-3">
        <summary className="min-h-[40px] cursor-pointer text-sm font-medium text-blue">Report card</summary>
        <div className="mt-2 space-y-3">
          <GraduationMeter h={h} />
          <dl className="grid grid-cols-2 gap-2 text-center sm:grid-cols-3">
            {([["Sent today / cap", `${s.daily_sent_utc} / ${s.cap}`], ["Total sent", d.totalSent], ["Inbox %", d.inboxPct === null ? "n/a" : `${d.inboxPct}%`], ["Spam rate", d.spamPct === null ? "n/a" : `${d.spamPct}%`], ["Bounce 14d", `${s.bouncePct}%`], ["Reply rate", `${d.replyPct}%`]] as [string, string | number][]).map(([k, v]) => (
              <div key={k} className="rounded-lg bg-white/60 p-2"><dt className="text-xs text-mute">{k}</dt><dd className="text-sm font-semibold">{v}</dd></div>
            ))}
          </dl>
          <p className="text-xs text-mute">Last IMAP check {d.lastCheck ? when(d.lastCheck) : "n/a"}</p>
          <ul className="space-y-0.5 text-xs">{d.events.length ? d.events.map((e, i) => <li key={i}><span className="text-mute">{when(e.at)}</span> {eventText(e.what, e.n, s.id)}</li>) : <li className="text-mute">No events yet</li>}</ul>
          <SenderControls id={s.id} status={s.status} limit={s.daily_limit} ceiling={s.ceiling} />
          <SenderStatusControl id={s.id} status={s.status} limit={s.daily_limit} ceiling={s.ceiling} />
        </div>
      </details>
    </Card>
  );
}
