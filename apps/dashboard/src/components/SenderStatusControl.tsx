"use client";
/** Status + daily cap (PR #18). One job: pick a status and cap, confirm in a second click, queue it for the worker. */
import { useState, useTransition } from "react";
import { changeSender } from "@/actions/fleet";

const STATUSES = ["INCUBATION", "WARMUP", "ACTIVE", "STANDBY"];
const WORDS: Record<string, string> = {
  QUEUED: "Queued. It applies after the next worker run (about a minute).", ALREADY_QUEUED: "Already queued.", NO_CHANGE: "Nothing to change.",
  BAD_STATUS: "Pick a valid status.", BAD_CAP: "Cap must be a whole number, 0 or more.", NOT_FOUND: "Mailbox not found.",
  ENGINE_OWNED: "The engine paused this mailbox (auth, cooldown or a spam/bounce breach). Wait for it to clear.",
};

export function SenderStatusControl({ id, status, limit, ceiling }: { id: number; status: string; limit: number; ceiling: number }) {
  const [next, setNext] = useState(STATUSES.includes(status) ? status : "STANDBY");
  const [cap, setCap] = useState(String(limit));
  const [armed, setArmed] = useState(false);
  const [msg, setMsg] = useState("");
  const [busy, start] = useTransition();
  const editable = STATUSES.includes(status);
  const send = () => start(async () => {
    const out = await changeSender(id, next === status ? null : next, Number(cap) === limit ? null : Number(cap));
    setMsg(WORDS[out.code] ?? "Could not queue."); setArmed(false);
  });
  if (!editable) return <p className="text-xs text-mute">Status is handled by the engine right now.</p>;
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <select className="field w-auto" value={next} onChange={(e) => { setNext(e.target.value); setArmed(false); }} aria-label="Status">
          {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <input className="field w-20" type="number" min={0} max={ceiling} value={cap} onChange={(e) => { setCap(e.target.value); setArmed(false); }} aria-label="Daily cap" />
        {!armed && <button className="btn-ghost min-h-[40px] px-3" disabled={busy} onClick={() => setArmed(true)}>Change status / cap</button>}
        {armed && <button className="btn-primary min-h-[40px] px-3" disabled={busy} onClick={send}>Confirm: {next}, cap {cap}</button>}
        {armed && <button className="btn-ghost min-h-[40px] px-3" onClick={() => setArmed(false)}>Cancel</button>}
      </div>
      <p className="text-xs text-mute" role="status">{msg || `Cap is clamped to ${ceiling} per day. Sending stays off until the owner turns it on.`}</p>
    </div>
  );
}
