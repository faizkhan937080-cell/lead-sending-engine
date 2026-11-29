"use client";
/** Limit control (SD3). One job: lower a sender's daily limit, or pause / resume it. The server clamps and refuses raises. */
import { useState, useTransition } from "react";
import { pauseSender, setLimit } from "@/actions/fleet";

const WORDS: Record<string, string> = {
  LIMIT_SET: "Limit saved", LIMIT_CAN_ONLY_LOWER: "You can only lower the limit", PAUSED: "Paused", RESUMED: "Resumed", NOT_ALLOWED: "Not allowed in this status",
};

export function SenderControls({ id, status, limit, ceiling }: { id: number; status: string; limit: number; ceiling: number }) {
  const [value, setValue] = useState(String(Math.min(limit, ceiling)));
  const [msg, setMsg] = useState("");
  const [busy, start] = useTransition();
  const run = (fn: () => Promise<{ code: string }>) => start(async () => { const o = await fn(); setMsg(WORDS[o.code] ?? "Could not save"); });
  const canPause = status === "ACTIVE", canResume = status === "STANDBY";
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <input className="field w-20" type="number" min={0} max={ceiling} value={value} onChange={(e) => setValue(e.target.value)} aria-label="Daily limit" />
        <button className="btn-ghost min-h-[40px] px-3" disabled={busy} onClick={() => run(() => setLimit(id, Number(value)))}>Lower limit</button>
        {(canPause || canResume) && <button className="btn-ghost min-h-[40px] px-3" disabled={busy} onClick={() => run(() => pauseSender(id, canPause))}>{canPause ? "Pause" : "Resume"}</button>}
      </div>
      <p className="text-xs text-mute">Hard ceiling {ceiling} per day. {msg}</p>
    </div>
  );
}
