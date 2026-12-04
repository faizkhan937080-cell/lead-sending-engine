"use client";
/** Mailbox fleet table (PR #32). One job: scannable rows (Email, Stage, Health, Cold today/Cap, Warm-up today, Spam %) and ONE Actions menu per row; Remove hides the row at once. */
import { useState, useTransition, type ReactNode } from "react";
import { changeSender, controlSender, removeMailbox } from "@/actions/fleet";
import { Dropdown, type Item } from "./Dropdown";
import { Confirm, Modal } from "./Modal";
import { Chip } from "./ui";

export type FleetRow = { id: number; email: string; status: string; stage: string; tone: "ok" | "warn" | "fail" | "mute"; tier: string; score: number; today: number; cap: number; wu: number; peer: number; spam: number | null; limit: number; ceiling: number; detail: ReactNode };
const MOVABLE = ["INCUBATION", "WARMUP", "ACTIVE", "STANDBY"];
const WORDS: Record<string, string> = { QUEUED: "Queued. Applies on the next worker run.", ALREADY_QUEUED: "Already queued.", NO_CHANGE: "Nothing to change.", BAD_CAP: "Cap must be a whole number, 0 or more.", ENGINE_OWNED: "Resume it first.", SENDER_REMOVED: "Removed.", NOT_FOUND: "Not found." };

export function FleetTable({ rows }: { rows: FleetRow[] }) {
  const [gone, setGone] = useState<number[]>([]);
  const [open, setOpen] = useState<number | null>(null);
  const [ask, setAsk] = useState<FleetRow | null>(null);
  const [capFor, setCapFor] = useState<FleetRow | null>(null);
  const [cap, setCap] = useState("");
  const [note, setNote] = useState("");
  const [busy, start] = useTransition();
  const say = (code: string) => setNote(WORDS[code] ?? "Could not apply.");
  const items = (r: FleetRow): Item[] => {
    const movable = MOVABLE.includes(r.status);
    return [
      { group: "Status" },
      r.status === "PAUSED" ? { label: "Resume", onSelect: () => start(async () => say((await controlSender(r.id, "RESUME")).code)) } : { label: "Pause", disabled: !movable, onSelect: () => start(async () => say((await controlSender(r.id, "PAUSE")).code)) },
      { label: "Move to Warmup", disabled: !movable || r.status === "WARMUP", onSelect: () => start(async () => say((await changeSender(r.id, "WARMUP", null)).code)) },
      { label: "Move to Standby", disabled: !movable || r.status === "STANDBY", onSelect: () => start(async () => say((await changeSender(r.id, "STANDBY", null)).code)) },
      { group: "Manage" },
      { label: "Edit Daily Cap", disabled: !movable, onSelect: () => { setCap(String(r.limit)); setCapFor(r); } },
      { label: open === r.id ? "Hide Activity & Scheduler" : "Activity & Scheduler", onSelect: () => setOpen(open === r.id ? null : r.id) },
      { group: "Danger" },
      { label: "Remove Mailbox", danger: true, onSelect: () => setAsk(r) },
    ];
  };
  const shown = rows.filter((r) => !gone.includes(r.id));
  return (
    <div className="space-y-2">
      <div className="glass overflow-x-auto">
        <table className="w-full min-w-[620px]">
          <thead><tr><th className="th">Email</th><th className="th">Stage</th><th className="th">Health</th><th className="th">Cold today / Cap</th><th className="th">Warm-up today</th><th className="th">Spam %</th><th className="th text-right">Actions</th></tr></thead>
          <tbody>
            {shown.map((r) => (
              <FragmentRow key={r.id} r={r} open={open === r.id}>
                <td className="td max-w-[220px] truncate font-medium">{r.email}</td>
                <td className="td"><Chip tone={r.tone}>{r.stage}</Chip></td>
                <td className="td">{r.score}/100 <span className="text-xs text-mute">{r.tier}</span></td>
                <td className="td">{r.today} / {r.cap}</td>
                <td className="td">{r.wu} sent · {r.peer} replies</td>
                <td className="td">{r.spam === null ? "n/a" : `${r.spam}%`}</td>
                <td className="td text-right"><Dropdown label="Actions" items={items(r)} /></td>
              </FragmentRow>
            ))}
          </tbody>
        </table>
        {!shown.length && <p className="py-6 text-center text-sm text-mute">No mailboxes. Use Add to create one.</p>}
      </div>
      <p className="text-xs text-mute" role="status">{note}</p>
      <Confirm open={ask !== null} title={`Remove ${ask?.email ?? ""}?`} body="Password will be wiped." action="Remove" danger busy={busy} onClose={() => setAsk(null)}
        onConfirm={() => { const r = ask!; setAsk(null); setGone((g) => [...g, r.id]); start(async () => { const out = await removeMailbox(r.id); say(out.code); if (!["SENDER_REMOVED", "ALREADY_REMOVED"].includes(out.code)) setGone((g) => g.filter((x) => x !== r.id)); }); }} />
      <Modal open={capFor !== null} title="Edit Daily Cap" onClose={() => setCapFor(null)}>
        <input className="field" type="number" min={0} max={capFor?.ceiling} value={cap} onChange={(e) => setCap(e.target.value)} aria-label="Daily cap" />
        <p className="mt-1 text-xs text-mute">Clamped to {capFor?.ceiling} per day.</p>
        <div className="mt-3 flex justify-end gap-2"><button className="btn-ghost" onClick={() => setCapFor(null)}>Cancel</button>
          <button className="btn-primary" disabled={busy || Number(cap) === capFor?.limit} onClick={() => { const r = capFor!; setCapFor(null); start(async () => say((await changeSender(r.id, null, Number(cap))).code)); }}>Save</button></div>
      </Modal>
    </div>
  );
}

function FragmentRow({ r, open, children }: { r: FleetRow; open: boolean; children: ReactNode }) {
  return (<><tr className="border-t border-line">{children}</tr>{open && <tr className="border-t border-line bg-sub"><td colSpan={7}>{r.detail}</td></tr>}</>);
}
