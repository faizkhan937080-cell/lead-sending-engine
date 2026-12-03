/** Conversation thread (PR #30). One job: Email 1, follow-ups, the lead's replies and yours, oldest first, with full headers. */
import { Chip } from "./ui";

export type Msg = { at: string | Date; from: string | null; to: string | null; subject: string; body: string; kind: "US" | "LEAD" | "YOU"; label: string };
const stamp = (v: string | Date) => new Date(v).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "medium" });
const TONE = { US: "bg-white/70", LEAD: "bg-blue/10", YOU: "bg-ok/10" } as const;

export function ThreadView({ thread }: { thread: Msg[] }) {
  if (!thread.length) return <p className="text-sm text-mute">No messages yet.</p>;
  return (
    <ol className="space-y-2" aria-label="Conversation">
      {thread.map((m, i) => (
        <li key={i} className={`rounded-xl p-3 ${TONE[m.kind]}`}>
          <div className="mb-1 flex flex-wrap items-center gap-1.5"><Chip tone={m.kind === "LEAD" ? "ok" : "mute"}>{m.label}</Chip><span className="text-xs text-mute">{stamp(m.at)}</span></div>
          <dl className="space-y-0.5 text-xs text-mute">
            <div className="flex gap-1"><dt className="w-14 shrink-0">From</dt><dd className="min-w-0 break-all text-ink">{m.from ?? "unknown"}</dd></div>
            <div className="flex gap-1"><dt className="w-14 shrink-0">To</dt><dd className="min-w-0 break-all text-ink">{m.to ?? "unknown"}</dd></div>
            <div className="flex gap-1"><dt className="w-14 shrink-0">Subject</dt><dd className="min-w-0 break-words text-ink">{m.subject || "(no subject)"}</dd></div>
          </dl>
          <p className="mt-2 whitespace-pre-wrap break-words text-sm">{m.body}</p>
        </li>
      ))}
    </ol>
  );
}
