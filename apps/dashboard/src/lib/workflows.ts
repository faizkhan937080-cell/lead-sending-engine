/** Cloud workflows the feed watches (PR #26). One job: the list, with the cron lines copied from .github/workflows. */
export const WORKFLOWS = [
  { file: "recovery_warmup.yml", label: "Warm-up + recovery", crons: ["*/30 * * * *"] },
  { file: "sender.yml", label: "Sender", crons: ["17 13,14,15 * * *", "43 4,5,6 * * *"] },
  { file: "imap_watcher.yml", label: "IMAP watcher", crons: ["*/10 * * * *"] },
  { file: "rollup_mirror.yml", label: "Rollup + mirror", crons: ["5 * * * *"] },
  { file: "backup.yml", label: "Backup", crons: ["0 2 */2 * *", "30 3 1 * *"] },
] as const;

export const EVENT_TEXT: Record<string, (n: number, sender: number | null) => string> = {
  warmup_round: (n) => `Warm-up round completed (${n} sent)`,
  placement_scan: (n) => `IMAP placement scan clean (${n} new checks)`,
  spam_rescued: (n) => `Spam rescued to inbox (${n})`,
  replies_sent: (n) => `${n} warm-up repl${n === 1 ? "y" : "ies"} sent`,
  auto_paused: (_n, s) => `Mailbox #${s ?? "?"} auto-paused (spam or bounce breach)`,
  WARMUP_RECOVERY_THROTTLE: (_n, s) => `Mailbox #${s ?? "?"} spam seen: stays in warm-up at 2-4 mails/day (recovery)`,
  inbox_cleaned: (n) => `Inbox cleaned (${n} junk replies removed)`,
  backup_saved: (n) => `Backup saved (${n} rows)`,
};
export const eventText = (kind: string, n: number, sender: number | null) => (EVENT_TEXT[kind] ?? (() => kind))(n, sender);
