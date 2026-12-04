/** Mailbox report card body (PR #26, PR #32). One job: scheduler, DNS, graduation meter and telemetry shown under a fleet row. */
import { AiToggle } from "@/components/AiToggle";
import { GraduationMeter } from "@/components/GraduationMeter";
import { Chip, when } from "@/components/ui";
import { nextWarmup, rampToday, type Health } from "@/lib/health";
import { eventText } from "@/lib/workflows";

export type S = { id: number; email: string; provider: string; geo_pool: string; status: string; warmup_day: number; daily_sent_utc: number; cap: number; daily_limit: number; ceiling: number; bouncePct: number };
export type D = { checks: number; spanDays: number; inboxPct: number | null; spamPct: number | null; totalSent: number; replyPct: number; queued: number; rescues: number; ai: "AI_AUTO" | "MANUAL"; wuSent: number; peerReplies: number; rescuesToday: number; lastCheck: string | null; lastWarmup: string | null; events: { what: string; n: number; at: string }[] };
type Dns = { name: string; status: string }[];

export function MailboxDetail({ s, d, h, dns }: { s: S; d: D; h: Health; dns?: Dns }) {
  const next = nextWarmup(s.status, d.lastWarmup);
  return (
    <div className="space-y-3 p-3">
      <p className="text-xs text-mute">{s.provider} / pool {s.geo_pool} · Last warm-up {d.lastWarmup ?? "n/a"} · Next {next ? when(next) : "paused"} · Ramp {rampToday(s.warmup_day)} fresh mails/day · Reply queue {d.queued} · Rescues {d.rescues}</p>
      <div className="flex flex-wrap gap-1.5">
        {(dns ?? []).map((c) => <Chip key={c.name} tone={c.status === "OK" ? "ok" : c.status === "FAIL" ? "fail" : "warn"}>{c.name.toUpperCase().replace("_DBL", "")}</Chip>)}
        {!dns && <span className="text-xs text-mute">DNS: free Gmail domain</span>}
      </div>
      <div className="flex flex-wrap items-center gap-2"><AiToggle level="MAILBOX" refId={s.id} mode={d.ai} label={s.email.split("@")[0]} /><span className="text-xs text-mute">Replies from this mailbox: AI needs All + Mailbox ON</span></div>
      <GraduationMeter h={h} />
      <dl className="grid grid-cols-2 gap-2 text-center sm:grid-cols-3">
        {([["Sent today / cap", `${s.daily_sent_utc} / ${s.cap}`], ["Total sent", d.totalSent], ["Inbox %", d.inboxPct === null ? "n/a" : `${d.inboxPct}%`], ["Spam rate", d.spamPct === null ? "n/a" : `${d.spamPct}%`], ["Bounce 14d", `${s.bouncePct}%`], ["Reply rate", `${d.replyPct}%`], ["Warm-Up Sent Today", d.wuSent], ["Peer Replies Sent Today", d.peerReplies], ["Pending Reply Queue", d.queued], ["Spam Rescues Today", d.rescuesToday]] as [string, string | number][]).map(([k, v]) => (
          <div key={k} className="rounded-xl bg-sub p-2"><dt className="text-xs text-mute">{k}</dt><dd className="text-sm font-semibold">{v}</dd></div>
        ))}
      </dl>
      <p className="text-xs text-mute">Last IMAP check {d.lastCheck ? when(d.lastCheck) : "n/a"}</p>
      <ul className="space-y-0.5 text-xs">{d.events.length ? d.events.map((e, i) => <li key={i}><span className="text-mute">{when(e.at)}</span> {eventText(e.what, e.n, s.id)}</li>) : <li className="text-mute">No events yet</li>}</ul>
    </div>
  );
}
