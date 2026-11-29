"use client";
/** Extraction Sync (SD8). One job: queue one Sheet sync now. */
import { useState, useTransition } from "react";
import { syncNow } from "@/actions/system";

export function SyncNow() {
  const [msg, setMsg] = useState("");
  const [busy, start] = useTransition();
  return (
    <div className="flex items-center gap-2">
      <button className="btn-ghost min-h-[36px] px-3" disabled={busy} onClick={() => start(async () => setMsg((await syncNow()).code === "QUEUED" ? "Sync queued" : "Could not queue"))}>Sync Now</button>
      {msg && <span className="text-xs text-mute" role="status">{msg}</span>}
    </div>
  );
}
