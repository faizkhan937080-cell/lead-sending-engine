/** Backup status card (PR #28). One job: last full backup, next one in 48 h, slot, size, checksum and recent history. */
import type { BackupRun } from "@/lib/queries/backup";
import { nextBackupIn } from "@/lib/queries/backup";
import { Chip, Empty, when } from "./ui";

const mb = (n: number) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

export function BackupStatus({ runs }: { runs: BackupRun[] }) {
  const last = runs.find((r) => r.status === "OK");
  if (!last) return <Empty>No backup yet. The first one runs on the next 2-day schedule.</Empty>;
  const next = nextBackupIn(last.created_at_utc);
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <div><div className="text-xs text-mute">Last full backup</div><div className="text-sm font-medium">{when(last.created_at_utc)}</div></div>
        <div><div className="text-xs text-mute">Next auto-backup</div><div className="text-sm font-medium">{next.due ? "Due now" : `in ${next.hours}h ${next.minutes}m`}</div></div>
        <div><div className="text-xs text-mute">Slot and size</div><div className="text-sm font-medium">{last.slot_used?.replace("lse-backup-", "") ?? "n/a"} · {mb(last.size_bytes)}</div></div>
        <div><div className="text-xs text-mute">SHA-256</div><Chip tone={last.verified ? "ok" : "warn"}>{last.verified ? "Verified" : "Not verified"}</Chip> <span className="text-xs text-mute">{last.sha256_checksum?.slice(0, 8)}</span></div>
      </div>
      <ul className="space-y-1 text-xs">
        {runs.map((r) => <li key={r.id} className="flex flex-wrap items-center gap-2"><Chip tone={r.status === "OK" ? "ok" : "fail"}>{r.status}</Chip><span>{when(r.created_at_utc)}</span><span className="text-mute">{r.slot_used?.replace("lse-backup-", "") ?? "-"} · {r.schema_version?.slice(0, 3) ? `schema ${r.schema_version.slice(0, 3)}` : ""}</span></li>)}
      </ul>
    </div>
  );
}
