"use client";
/** Mailbox control panel (PR #29). One job: pause / resume, move to standby or warm-up, set the daily cap, remove (two steps). */
import { useState, useTransition } from "react";
import { changeSender, controlSender } from "@/actions/fleet";
import { Modal } from "./Modal";

const WORDS: Record<string, string> = {
  QUEUED: "Queued. It applies after the next worker run (about a minute).", ALREADY_QUEUED: "Already queued.", NO_CHANGE: "Nothing to change.",
  BAD_CAP: "Cap must be a whole number, 0 or more.", NOT_FOUND: "Mailbox not found.", ENGINE_OWNED: "Paused by the engine or by you. Resume it first.", BAD_STATUS: "Pick a valid status.",
};
const MOVABLE = ["INCUBATION", "WARMUP", "ACTIVE", "STANDBY"];

export function MailboxControlPanel({ id, email, status, limit, ceiling }: { id: number; email: string; status: string; limit: number; ceiling: number }) {
  const [cap, setCap] = useState(String(limit));
  const [msg, setMsg] = useState("");
  const [step, setStep] = useState<0 | 1 | 2>(0);
  const [typed, setTyped] = useState("");
  const [busy, start] = useTransition();
  const say = (code: string) => setMsg(WORDS[code] ?? "Could not queue.");
  const act = (action: string) => start(async () => { say((await controlSender(id, action)).code); setStep(0); setTyped(""); });
  const move = (to: string | null, to_cap: number | null) => start(async () => { say((await changeSender(id, to, to_cap)).code); });
  const paused = status === "PAUSED", movable = MOVABLE.includes(status);
  return (
    <div className="mt-3 space-y-2 border-t border-ink/5 pt-3" aria-label={`Control panel for ${email}`}>
      <div className="text-xs font-semibold uppercase tracking-wide text-mute">Control panel</div>
      <div className="flex flex-wrap gap-2">
        {paused ? <button className="btn-primary min-h-[40px] px-3" disabled={busy} onClick={() => act("RESUME")}>Resume</button>
          : <button className="btn-ghost min-h-[40px] px-3" disabled={busy || !movable} onClick={() => act("PAUSE")}>Pause</button>}
        <button className="btn-ghost min-h-[40px] px-3" disabled={busy || !movable || status === "STANDBY"} onClick={() => move("STANDBY", null)}>Move to Standby</button>
        <button className="btn-ghost min-h-[40px] px-3" disabled={busy || !movable || status === "WARMUP"} onClick={() => move("WARMUP", null)}>Move to Warmup</button>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <input className="field w-20" type="number" min={0} max={ceiling} value={cap} onChange={(e) => setCap(e.target.value)} aria-label="Daily cap" />
        <button className="btn-ghost min-h-[40px] px-3" disabled={busy || !movable || Number(cap) === limit} onClick={() => move(null, Number(cap))}>Update Daily Cap</button>
        <button className="btn-danger min-h-[40px] px-3" disabled={busy} onClick={() => setStep(1)}>Remove Mailbox</button>
      </div>
      <p className="text-xs text-mute" role="status">{msg || `Cap is clamped to ${ceiling} per day. Sending stays off until the owner turns it on.`}</p>
      <Modal open={step > 0} title="Remove this mailbox?" onClose={() => { setStep(0); setTyped(""); }}>
        {step === 1 ? <p className="text-sm text-mute">{email} leaves the active fleet and its saved app password is wiped. Sent history stays. Step 1 of 2.</p>
          : <label className="block text-sm text-mute">Type REMOVE to confirm. Step 2 of 2.<input className="field mt-2" value={typed} onChange={(e) => setTyped(e.target.value)} aria-label="Type REMOVE" /></label>}
        <div className="mt-4 flex justify-end gap-2">
          <button className="btn-ghost" onClick={() => { setStep(0); setTyped(""); }}>Cancel</button>
          {step === 1 ? <button className="btn-danger" onClick={() => setStep(2)}>Continue</button>
            : <button className="btn-danger" disabled={busy || typed !== "REMOVE"} onClick={() => act("REMOVE")}>Remove Mailbox</button>}
        </div>
      </Modal>
    </div>
  );
}
