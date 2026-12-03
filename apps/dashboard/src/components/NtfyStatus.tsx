"use client";
/** ntfy connection card (PR #27). One job: show connected or not, and a Send Test Notification button. */
import { useState, useTransition } from "react";
import { sendTestNotification } from "@/actions/ntfy";
import { Chip } from "./ui";

export function NtfyStatus({ connected, dashboard }: { connected: boolean; dashboard: boolean }) {
  const [note, setNote] = useState("");
  const [busy, start] = useTransition();
  return (
    <div className="glass flex flex-wrap items-center gap-2 p-2 text-sm">
      <span className="px-2">Phone alerts (ntfy)</span>
      <Chip tone={connected ? "ok" : "warn"}>{connected ? "Connected" : "Not connected"}</Chip>
      <button className="btn-ghost min-h-[36px] px-3 text-xs" disabled={!dashboard || busy}
        onClick={() => start(async () => { setNote(((await sendTestNotification()).code ?? "").replaceAll("_", " ").toLowerCase()); })}>Send Test Notification</button>
      {connected && !dashboard && <span className="text-xs text-mute">Workers are connected. Add NTFY_TOPIC_URL in Vercel to test from here.</span>}
      {!connected && <span className="text-xs text-mute">Add NTFY_TOPIC_URL (or NTFY_TOPIC) in GitHub Secrets and Vercel.</span>}
      {note && <span className="text-xs text-mute" role="status">{note}</span>}
    </div>
  );
}
