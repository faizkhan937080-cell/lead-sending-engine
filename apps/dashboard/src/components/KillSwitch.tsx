"use client";
/** Global Kill-Switch (SD7). One job: confirm, then turn sending OFF. Turning it ON stays an owner decision. */
import { useState, useTransition } from "react";
import { killSwitch } from "@/actions/system";
import { Confirm } from "./Modal";

export function KillSwitch({ enabled }: { enabled: boolean }) {
  const [open, setOpen] = useState(false);
  const [msg, setMsg] = useState("");
  const [busy, start] = useTransition();
  const run = () => start(async () => {
    const out = await killSwitch();
    setMsg(out.code === "TURNED_OFF" ? "Sending is now OFF." : out.code === "ALREADY_OFF" ? "Already OFF." : "Could not switch off.");
    setOpen(false);
  });
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-medium">GLOBAL_SEND_ENABLED</span>
        <span className={`chip ${enabled ? "chip-ok" : "chip-fail"}`}>{enabled ? "ON" : "OFF"}</span>
      </div>
      {enabled ? (
        <button className="btn-danger" onClick={() => setOpen(true)}>Stop all sending</button>
      ) : (
        <p className="text-xs text-mute">Sending is off. Only the owner can turn it back on, directly in the database.</p>
      )}
      {msg && <p className="text-xs text-mute" role="status">{msg}</p>}
      <Confirm open={open} title="Stop all sending?" danger busy={busy} action="Stop sending now" onClose={() => setOpen(false)} onConfirm={run}
        body="Every mailbox stops before its next email. Replies already queued are not sent. You cannot turn sending back on from this page." />
    </div>
  );
}
