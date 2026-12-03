/** Fleet health summary (PR #31). One job: mailboxes by stage, fleet averages and the next mailbox to graduate. */
import type { summarize } from "@/lib/fleet-summary";
import { STAGES } from "@/lib/fleet-summary";
import { Chip, Empty } from "./ui";

const pct = (v: number | null) => (v === null ? "n/a" : `${v}%`);

export function FleetSummary({ f }: { f: ReturnType<typeof summarize> }) {
  if (!f.total) return <Empty>No mailboxes yet. Add one in Mailboxes.</Empty>;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-1.5">{STAGES.map((s) => <Chip key={s} tone={s === "AUTH_PAUSED" && f.stages[s] ? "fail" : f.stages[s] ? "ok" : "mute"}>{s.replace("_", " ")} {f.stages[s]}</Chip>)}</div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <div><div className="text-xs text-mute">Average health</div><div className="text-lg font-semibold">{f.avgHealth === null ? "n/a" : `${f.avgHealth}/100`}</div></div>
        <div><div className="text-xs text-mute">Inbox placement</div><div className="text-lg font-semibold">{pct(f.avgInbox)}</div></div>
        <div><div className="text-xs text-mute">Spam rate</div><div className="text-lg font-semibold">{pct(f.avgSpam)}</div></div>
        <div><div className="text-xs text-mute">Bounce rate</div><div className="text-lg font-semibold">{pct(f.avgBounce)}</div></div>
      </div>
      <p className="text-xs text-mute">{f.next ? `Next to graduate: mailbox #${f.next.id}, Day ${f.next.days}/14, ${f.next.checks}/10 placement checks.` : "No mailbox is waiting to graduate."}</p>
    </div>
  );
}
