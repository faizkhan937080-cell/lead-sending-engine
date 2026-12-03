/** Master status bar (PR #31). One job: the four switches that matter, the backup countdown and quick links, always at the top. */
import Link from "next/link";
import { nextBackupIn, type BackupRun } from "@/lib/queries/backup";
import { Chip } from "./ui";

type Flags = { GLOBAL_SEND_ENABLED?: boolean; DRY_RUN?: boolean; APPROVAL_MODE?: boolean };
const LINKS = [["/fleet", "Mailboxes"], ["/inbox", "Replies"], ["/copy", "Copy Studio"]] as const;

export function MasterBar({ flags, ntfy, backups }: { flags: Flags; ntfy: boolean; backups: BackupRun[] }) {
  const last = backups.find((b) => b.status === "OK");
  const next = last ? nextBackupIn(last.created_at_utc) : null;
  return (
    <div className="glass flex flex-wrap items-center gap-2 p-3 text-xs" aria-label="Master status">
      <Chip tone={flags.GLOBAL_SEND_ENABLED ? "ok" : "fail"}>{flags.GLOBAL_SEND_ENABLED ? "Sending ON" : "Sending OFF"}</Chip>
      <Chip tone={flags.DRY_RUN ? "warn" : "ok"}>{flags.DRY_RUN ? "DRY_RUN on" : "DRY_RUN off"}</Chip>
      <Chip tone={flags.APPROVAL_MODE ? "ok" : "warn"}>{flags.APPROVAL_MODE ? "APPROVAL_MODE on" : "APPROVAL_MODE off"}</Chip>
      <Chip tone={ntfy ? "ok" : "warn"}>{ntfy ? "ntfy connected" : "ntfy not connected"}</Chip>
      <Chip tone={next && !next.due ? "ok" : "warn"}>{!next ? "Backup: none yet" : next.due ? "Backup due now" : `Next backup in ${next.hours}h ${next.minutes}m`}</Chip>
      <span className="ml-auto flex gap-3">{LINKS.map(([h, l]) => <Link key={h} href={h} className="font-medium text-blue">{l}</Link>)}</span>
    </div>
  );
}
