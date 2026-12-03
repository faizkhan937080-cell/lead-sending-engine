"use client";
/** Prospect Timeline Drawer (SD15). One job: P1 signal -> cold emails -> LinkedIn -> website/Cal.com -> replies, plus actions. */
import { useEffect, useState } from "react";
import { openTimeline } from "@/actions/inbox";
import { ReplyActions } from "./ReplyActions";
import { ReplyBox } from "./ReplyBox";
import { StagePicker } from "./StagePicker";
import { Chip, when } from "./ui";

type T = NonNullable<Awaited<ReturnType<typeof openTimeline>>>;
const Step = ({ title, children }: { title: string; children: React.ReactNode }) => (
  <li className="border-l-2 border-blue/30 pl-3"><div className="text-xs font-semibold uppercase tracking-wide text-mute">{title}</div><div className="text-sm">{children}</div></li>
);

export function TimelineDrawer({ id, onClose, onDone }: { id: number; onClose: () => void; onDone: (code: string) => void }) {
  const [t, setT] = useState<T | null | undefined>(undefined);
  useEffect(() => { let live = true; openTimeline(id).then((r) => live && setT(r)); return () => { live = false; }; }, [id]);
  const lead = t?.lead;
  const site = lead && /(cal|form|website)/i.test(lead.source_platform ?? "");
  const stamp = (v: string | Date | null) => (v ? new Date(v).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "medium" }) : "never");
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-ink/30 backdrop-blur-sm" onClick={onClose}>
      <aside className="glass-solid h-full w-full max-w-lg overflow-y-auto p-4" onClick={(e) => e.stopPropagation()} aria-label="Prospect timeline">
        <div className="mb-3 flex items-center justify-between"><h2 className="text-base font-semibold">Prospect timeline</h2><button className="btn-ghost min-h-[36px] px-3" onClick={onClose}>Close</button></div>
        {t === undefined && <p className="text-sm text-mute">Loading</p>}
        {t === null && <p className="text-sm text-mute">Could not load this item.</p>}
        {t && (
          <div className="space-y-4">
            <ol className="space-y-3">
              <Step title="P1 signal">{lead ? `${lead.company_name ?? lead.full_name ?? "Lead"}: ${lead.signal_category ?? "no signal"} (score ${lead.lead_score})` : "Lead not linked"}</Step>
              <Step title="Website audit signal">{lead?.audit_fact ?? "No audit signal"}</Step>
              <Step title="Assigned Gmail ID">{t.item?.mailbox ?? "Not assigned"}</Step>
              <Step title="Email 1 and follow-ups">{t.emails.length ? t.emails.map((e) => <div key={e.touch_number} className="mt-1 rounded-lg bg-white/70 p-2">Touch {e.touch_number}: {e.subject ?? "no subject"} <Chip>{e.status}</Chip> <span className="text-xs text-mute">{stamp(e.sent_at_utc)}</span><p className="mt-1 whitespace-pre-wrap break-words text-xs text-mute">{e.body}</p></div>) : "No emails sent"}</Step>
              <Step title="LinkedIn manual note">{lead?.linkedin_note_at_utc ? `Done ${when(lead.linkedin_note_at_utc)}` : "Not done"}</Step>
              <Step title="Website form / Cal.com">{site ? `Came from ${lead?.source_platform}` : "No inbound form or booking"}</Step>
              <Step title="Replies">{t.replies.length ? t.replies.map((r) => <div key={r.id} className="mt-1 rounded-lg bg-white/70 p-2"><Chip tone="ok">{r.intent_class}</Chip> <span className="text-xs text-mute">{stamp(r.created_at)}</span><p className="mt-1 whitespace-pre-wrap break-words text-sm">{r.reply_visible_text}</p></div>) : "No replies"}</Step>
            </ol>
            {lead && <StagePicker leadId={lead.id} stage={lead.deal_stage} />}
            {lead && t.item && <ReplyBox id={id} mailbox={t.item.mailbox} locked={lead.status === "HUMAN_HANDOFF"} onDone={onDone} />}
            {t.item && <ReplyActions id={id} leadId={lead?.id ?? null} msgId={t.item.latest_msg_id} intent={t.item.intent_class} status={t.item.status} onDone={onDone} />}
          </div>
        )}
      </aside>
    </div>
  );
}
