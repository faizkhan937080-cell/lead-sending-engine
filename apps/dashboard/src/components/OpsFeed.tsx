/** Live operations + cron heartbeat (PR #26). One job: last run, next run and status per workflow, then the event log. */
import { Chip, Empty, when } from "@/components/ui";
import type { Run } from "@/lib/queries/ops";

const tone = (s: string): "ok" | "warn" | "fail" | "mute" => (s === "success" ? "ok" : s === "failure" || s === "timed_out" ? "fail" : s === "unknown" || s === "no runs yet" ? "mute" : "warn");

export function OpsFeed({ runs, log }: { runs: Run[]; log: { at: string; workflow: string; text: string }[] }) {
  return (
    <div className="space-y-4">
      <ul className="divide-y divide-ink/5">
        {runs.map((r) => (
          <li key={r.file} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
            <span className="font-medium">{r.label}</span>
            <span className="flex flex-wrap items-center gap-2 text-xs text-mute">
              <span>Last run {r.last ? when(r.last) : "n/a"}</span><span>Next {r.next ? when(r.next) : "n/a"}</span>
              <Chip tone={tone(r.status)}>{r.status}</Chip>
            </span>
          </li>
        ))}
      </ul>
      {log.length ? (
        <ul className="space-y-1 text-xs">
          {log.map((e, i) => <li key={i} className="flex gap-2"><span className="shrink-0 text-mute">{when(e.at)}</span><span className="min-w-0 break-words">{e.text}</span></li>)}
        </ul>
      ) : <Empty>No activity logged yet. The next warm-up run writes the first lines.</Empty>}
    </div>
  );
}
