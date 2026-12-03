"use client";
/** Reply composer (PR #30). One job: From locked, To pill, CC/BCC, subject, body, snippets, signature, send and delivery state. */
import { useState, useTransition } from "react";
import { sendHumanReply } from "@/actions/inbox";
import { deliveryView, type Delivery } from "@/lib/delivery";
import { Confirm } from "./Modal";
import { Chip, when } from "./ui";

const SNIPPETS: [string, string][] = [
  ["Share Calendar Link", "Happy to walk you through it. Here is my calendar, pick any time that suits you: [calendar link]"],
  ["Send Quick Audit", "I put together a short audit of your site with the three fixes I would make first. Sending it over in my next message."],
  ["Follow Up Next Week", "No rush at all. I will check back with you early next week."],
];
type Props = { id: number; from: string | null; to: string | null; senderName: string | null; subject: string; locked: boolean; delivery: Delivery; onSent: (code: string) => void };

export function ReplyComposer({ id, from, to, senderName, subject: first, locked, delivery, onSent }: Props) {
  const [subject, setSubject] = useState(first);
  const [body, setBody] = useState("");
  const [cc, setCc] = useState(""), [bcc, setBcc] = useState("");
  const [sig, setSig] = useState(true), [more, setMore] = useState(false), [ask, setAsk] = useState(false);
  const [note, setNote] = useState("");
  const [busy, start] = useTransition();
  const view = deliveryView(delivery);
  const text = sig && senderName ? `${body.trim()}\n\n${senderName}` : body.trim();
  const send = () => start(async () => {
    const r = await sendHumanReply(id, { body: text, subject, cc, bcc });
    setAsk(false); setNote(r.code === "QUEUED" ? (r.woke ? "Queued. The worker was started now." : "Queued. It goes out on the next scheduled worker run.") : r.code.replaceAll("_", " ").toLowerCase());
    if (r.code === "QUEUED") setBody("");
    onSent(r.code);
  });
  return (
    <div className="space-y-2">
      <div className="text-xs font-semibold uppercase tracking-wide text-mute">Reply</div>
      <div className="flex flex-wrap items-center gap-1.5 text-sm"><span className="w-12 text-xs text-mute">From</span><Chip>{from ?? "unassigned"}</Chip><span className="text-xs text-mute">locked to this mailbox</span></div>
      <div className="flex flex-wrap items-center gap-1.5 text-sm"><span className="w-12 text-xs text-mute">To</span><Chip tone="ok">{to ?? "unknown"}</Chip>
        <button className="btn-ghost min-h-[32px] px-2 text-xs" onClick={() => setMore(!more)}>{more ? "Hide CC / BCC" : "CC / BCC"}</button></div>
      {more && <div className="grid gap-2 sm:grid-cols-2">
        <input className="field" value={cc} onChange={(e) => setCc(e.target.value)} placeholder="CC (comma separated)" aria-label="CC" />
        <input className="field" value={bcc} onChange={(e) => setBcc(e.target.value)} placeholder="BCC (comma separated)" aria-label="BCC" /></div>}
      <input className="field w-full" value={subject} maxLength={200} onChange={(e) => setSubject(e.target.value)} aria-label="Subject" />
      <textarea className="field min-h-[180px] w-full" maxLength={2000} value={body} onChange={(e) => setBody(e.target.value)} aria-label="Reply text" placeholder="Type your reply" />
      <div className="flex flex-wrap gap-1.5">{SNIPPETS.map(([label, s]) => <button key={label} className="btn-ghost min-h-[32px] px-2 text-xs" onClick={() => setBody((b) => (b ? `${b}\n${s}` : s))}>{label}</button>)}</div>
      <label className="flex items-center gap-2 text-xs text-mute"><input type="checkbox" checked={sig} onChange={(e) => setSig(e.target.checked)} />Add signature{senderName ? `: ${senderName}` : ""}</label>
      {sig && senderName && <p className="whitespace-pre-wrap rounded-lg bg-white/60 p-2 text-xs text-mute">{text.slice(-200)}</p>}
      <div className="flex flex-wrap items-center gap-2">
        <button className="btn-primary" disabled={!body.trim() || busy} onClick={() => setAsk(true)}>Send Reply</button>
        {view && <Chip tone={view.label === "Sent" ? "ok" : view.label === "Failed" ? "fail" : "warn"}>{view.label}{view.label === "Sent" && view.at ? ` at ${when(view.at)}` : ""}</Chip>}
        {view?.retry && <button className="btn-ghost min-h-[36px] px-3 text-xs" disabled={!body.trim() || busy} onClick={() => setAsk(true)}>Retry</button>}
      </div>
      {view?.reason && <p className="text-xs text-mute">{view.reason} Type the reply again and press Retry.</p>}
      {note && <p className="text-xs text-mute" role="status">{note}. Press Close and reopen to see the new state.</p>}
      <Confirm open={ask} title="Send this reply?" busy={busy} action="Send" onClose={() => setAsk(false)} onConfirm={send}
        body={locked ? "This lead is already locked to you." : "Sent from the same mailbox in the same thread. After this the lead is locked to you and no automatic mail goes out again."} />
    </div>
  );
}
