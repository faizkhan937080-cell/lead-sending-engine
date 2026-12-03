/** Pro KPI strip (PR #26). One job: the seven headline numbers on the home screen. */
import { Stat } from "@/components/ui";

type K = { sentToday: number; email1: number; followups: number; replies: number; positive: number; bouncePct: number; spamPct: number | null };

export function KpiStrip({ k }: { k: K }) {
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
      <Stat label="Sent today" value={k.sentToday} />
      <Stat label="Email 1 sent" value={k.email1} hint="all time" />
      <Stat label="Follow-ups sent" value={k.followups} />
      <Stat label="Total replies" value={k.replies} />
      <Stat label="Positive replies" value={k.positive} />
      <Stat label="Bounce rate" value={`${k.bouncePct}%`} hint="last 14 days" />
      <Stat label="Spam rate" value={k.spamPct === null ? "n/a" : `${k.spamPct}%`} hint={k.spamPct === null ? "no placement data" : "last 14 days"} />
    </div>
  );
}
