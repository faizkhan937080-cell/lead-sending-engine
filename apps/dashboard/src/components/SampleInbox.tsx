"use client";
/** Inbox sample preview (PR #32). One job: demo threads for one or many mailboxes. Switching a thread switches From, Re: and sign-off. Nothing is saved or sent. */
import { useState } from "react";
import { samplesFor, type Mode, type Sample } from "@/lib/inbox-samples";
import { stageLabel, formatPacket } from "@/lib/reply-brain/packet";
import { AiToggle } from "./AiToggle";
import { BotRing } from "./BotRing";
import { ReplyComposer } from "./ReplyComposer";
import { ThreadView, type Msg } from "./ThreadView";
import { Chip } from "./ui";

const BAND = { green: "chip-ok", amber: "chip-warn", red: "chip-fail" } as const;
const noDelivery = { status: null, reason: null, sentAt: null } as never;

export function SampleInbox({ mode }: { mode: Mode }) {
  const list = samplesFor(mode);
  const [pick, setPick] = useState<string>(list[0]?.id ?? "");
  const [sent, setSent] = useState<Record<string, Msg[]>>({});
  const cur: Sample | undefined = list.find((s) => s.id === pick) ?? list[0];
  if (!cur) return null;
  const thread = [...cur.thread, ...(sent[cur.id] ?? [])];
  return (
    <div className="space-y-3">
      <div className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm font-medium text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-200" role="note">SAMPLE PREVIEW — Demo data only. Nothing is read from or written to your database, and no mail is sent.</div>
      <ul className="space-y-2">
        {list.map((s) => (
          <li key={s.id}><button className={`glass flex w-full flex-wrap items-center gap-1.5 p-3 text-left ${s.id === cur.id ? "ring-2 ring-blue" : ""}`} onClick={() => setPick(s.id)}>
            <span className={`chip ${BAND[s.band]}`}>{s.waited}m</span><Chip>via {s.from}</Chip><Chip tone="ok">{stageLabel(1)}</Chip><Chip tone="ok">Interested</Chip><BotRing p={s.bot} evidence={s.bot ? { headers: [{ name: "Precedence: bulk", points: 30 }], rule: "BELOW_CONFIRMATION" } : null} />
            <span className="truncate text-sm font-medium">{s.company}</span>
            <span className="w-full truncate text-sm text-mute">{s.thread[1].body}</span></button></li>
        ))}
      </ul>
      <div className="glass space-y-3 p-3">
        <div className="flex flex-wrap items-center gap-2" aria-label="AI reply switches (demo)"><AiToggle demo level="GLOBAL" mode="AI_AUTO" label="All" /><AiToggle demo level="MAILBOX" refId={1} mode="AI_AUTO" label={cur.sender} /><AiToggle demo level="THREAD" refId={1} mode="MANUAL" label="This thread" /></div>
        <ThreadView thread={thread} />
        <ReplyComposer key={cur.id} id={0} demo question={cur.thread[1].body} packetText={formatPacket({ persona: { name: cur.senderName, mailbox: cur.from }, lead: { company_name: cur.company, full_name: cur.leadName }, thread: cur.thread, botPct: cur.bot })} from={cur.from} to={cur.to} senderName={cur.senderName} subject={`Re: site speed at ${cur.company}`} locked={false} delivery={noDelivery}
          onSent={() => undefined} onDemo={(m) => setSent((p) => ({ ...p, [cur.id]: [...(p[cur.id] ?? []), { at: new Date().toISOString(), from: cur.from, to: cur.to, subject: m.subject, body: m.body, kind: "YOU", label: "Your reply (demo)" }] }))} />
      </div>
    </div>
  );
}
