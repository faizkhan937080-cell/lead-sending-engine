"use client";
/** Prospect drawer (SD15, PR #27, PR #30). One job: signal, audit, mailbox, the full thread, the reply composer, deal stage, actions. */
import { AiToggle } from "./AiToggle";
import { BotRing } from "./BotRing";
import { stageOf } from "@/lib/reply-brain/packet";
import { useEffect, useState } from "react";
import { openTimeline } from "@/actions/inbox";
import { ReplyActions } from "./ReplyActions";
import { ReplyComposer } from "./ReplyComposer";
import { StagePicker } from "./StagePicker";
import { ThreadView } from "./ThreadView";
import { Chip, when } from "./ui";

type T = NonNullable<Awaited<ReturnType<typeof openTimeline>>>;
const Step = ({ title, children }: { title: string; children: React.ReactNode }) => (
  <li className="border-l-2 border-blue/30 pl-3"><div className="text-xs font-semibold uppercase tracking-wide text-mute">{title}</div><div className="text-sm">{children}</div></li>
);

export function TimelineDrawer({ id, onClose, onDone }: { id: number; onClose: () => void; onDone: (code: string) => void }) {
  const [t, setT] = useState<T | null | undefined>(undefined);
  const [tick, setTick] = useState(0);
  useEffect(() => { let live = true; openTimeline(id).then((r) => live && setT(r)); return () => { live = false; }; }, [id, tick]);
  const lead = t?.lead;
  const site = lead && /(cal|form|website)/i.test(lead.source_platform ?? "");
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-ink/30 backdrop-blur-sm" onClick={onClose}>
      <aside className="glass-solid h-full w-full max-w-2xl overflow-y-auto p-4" onClick={(e) => e.stopPropagation()} aria-label="Prospect timeline">
        <div className="mb-3 flex items-center justify-between"><h2 className="flex items-center gap-2 text-base font-semibold">Conversation{t?.item && <BotRing p={t.item.bot_probability ?? null} type={t.item.bot_type} evidence={t.item.bot_evidence} />}</h2>
          <div className="flex gap-2"><button className="btn-ghost min-h-[36px] px-3" onClick={() => setTick(tick + 1)}>Refresh</button><button className="btn-ghost min-h-[36px] px-3" onClick={onClose}>Close</button></div></div>
        {t === undefined && <p className="text-sm text-mute">Loading</p>}
        {t === null && <p className="text-sm text-mute">Could not load this item.</p>}
        {t && (
          <div className="space-y-4">
            <ol className="space-y-3">
              <Step title="P1 signal">{lead ? `${lead.company_name ?? lead.full_name ?? "Lead"}: ${lead.signal_category ?? "no signal"} (score ${lead.lead_score})` : "Lead not linked"}</Step>
              <Step title="Website audit signal">{lead?.audit_fact ?? "No audit signal"}</Step>
              <Step title="Assigned Gmail ID">{t.item?.mailbox ?? "Not assigned"}</Step>
              <Step title="LinkedIn manual note">{lead?.linkedin_note_at_utc ? `Done ${when(lead.linkedin_note_at_utc)}` : "Not done"}</Step>
              <Step title="Website form / Cal.com">{site ? `Came from ${lead?.source_platform}` : "No inbound form or booking"}</Step>
            </ol>
            <ThreadView thread={t.thread} />
            {t.item && (
              <div className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-sub p-2" aria-label="AI reply switches">
                <Chip tone="ok">{stageOf(t.thread)}</Chip>
                <AiToggle level="THREAD" refId={id} mode={t.toggles.thread} label="This thread" />
                <span className="text-xs text-mute">Mailbox {t.toggles.mailbox === "AI_AUTO" ? "ON" : "Manual"} · All {t.toggles.global === "AI_AUTO" ? "ON" : "Manual"}</span>
              </div>)}
            {lead && t.item && <ReplyComposer key={tick} id={id} question={[...t.thread].reverse().find((m) => m.kind === "LEAD")?.body ?? ""} from={t.item.mailbox} to={t.item.lead_email} senderName={t.item.sender_name} subject={t.subject}
              locked={lead.status === "HUMAN_HANDOFF"} delivery={t.delivery} onSent={onDone} />}
            {lead && <StagePicker leadId={lead.id} stage={lead.deal_stage} />}
            {t.item && <ReplyActions id={id} leadId={lead?.id ?? null} msgId={t.item.latest_msg_id} intent={t.item.intent_class} status={t.item.status} onDone={onDone} />}
          </div>
        )}
      </aside>
    </div>
  );
}
