/** Plain-language meaning of each of the 8 health checks (PR #31). One job: say what a check measures and what to do if it is red. */
export const EXPLAIN: Record<string, { what: string; fix: string }> = {
  guard: { what: "Checks that the safety rules file has not been changed since you approved it.", fix: "If red, stop sending and ask for a review before anything else." },
  compliance: { what: "Makes sure every email footer has a real postal address and no lead is outside US, India or UK.", fix: "Set the business address, or remove the out-of-region leads." },
  deliver: { what: "Bounce rate over 14 days (limit 2%) and spam-folder rate in placement tests (limit 0.10%).", fix: "Slow down sending and let the warm-up mailboxes recover." },
  heartbeat: { what: "Shows the cloud runners are alive: last IMAP or roll-up activity should be under 30 minutes.", fix: "Open GitHub Actions and re-run the IMAP watcher or roll-up workflow." },
  sync: { what: "Leads are copied from the Google Sheet to the database and the sync should be under 24 hours old.", fix: "Press Sync Now. If dead-letter stays high, check the Sheet columns." },
  drive: { what: "The Sheet, Screenshots and Backups folders on Drive must still be editable by the robot account.", fix: "Re-share the Drive item with the service account as Editor." },
  dnc: { what: "Every do-not-contact entry made here must reach the Sheet so it can never be mailed again.", fix: "Press Sync Now to push the pending rows." },
  auth: { what: "A mailbox whose login failed is paused automatically so it is not blocked by the provider.", fix: "Open Mailboxes and re-enter that mailbox's app password." },
};
