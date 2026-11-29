"use client";
/** Reply item actions (SD2, SD9, SD12, SD21). One job: the buttons in the drawer, each with its own confirm where it is final. */
import { useState, useTransition } from "react";
import { adoptReferral, approveAndSend, forgetLead, markDnc, snooze, subsequence } from "@/actions/inbox";
import { Confirm } from "./Modal";

type Props = { id: number; leadId: number | null; msgId: string | null; intent: string; status: string; onDone: (code: string) => void };
const SUBS: [string, string, number][] = [
  ["Pricing Chase +3d", "PRICING_CHASE", 0], ["Referral Handoff", "REFERRAL_HANDOFF", 0],
  ["Nurture 30d", "NURTURE", 0], ["Nurture 60d", "NURTURE", 1], ["Nurture 90d", "NURTURE", 2],
];

export function ReplyActions({ id, leadId, msgId, intent, status, onDone }: Props) {
  const [ask, setAsk] = useState<null | "dnc" | "forget" | "send">(null);
  const [busy, start] = useTransition();
  const run = (fn: () => Promise<{ code: string }>) => start(async () => { onDone((await fn()).code); setAsk(null); });
  const canSend = status === "PENDING" && Boolean(msgId);
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <button className="btn-primary" disabled={!canSend || busy} onClick={() => setAsk("send")}>Approve &amp; Send</button>
        {intent === "REFERRAL_HOT" && <button className="btn-ghost" disabled={busy} onClick={() => run(() => adoptReferral(id))}>Adopt Referral Contact</button>}
        <button className="btn-ghost" disabled={busy} onClick={() => setAsk("dnc")}>Mark DNC</button>
        {leadId && <button className="btn-danger" disabled={busy} onClick={() => setAsk("forget")}>Forget lead</button>}
      </div>
      <div className="flex flex-wrap gap-2">
        {SUBS.map(([label, kind, step]) => (
          <button key={label} className="btn-ghost min-h-[34px] px-3 text-xs" disabled={busy || !leadId} onClick={() => run(() => subsequence(id, kind, step))}>{label}</button>
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        {[30, 60, 90].map((d) => <button key={d} className="btn-ghost min-h-[34px] px-3 text-xs" disabled={busy} onClick={() => run(() => snooze(id, d))}>Snooze {d}d</button>)}
      </div>
      <Confirm open={ask === "send"} title="Send this reply?" busy={busy} action="Send" onClose={() => setAsk(null)}
        onConfirm={() => run(() => approveAndSend(id, msgId ?? ""))} body="The reply is queued once. If you already answered by hand, or the message changed, nothing is sent." />
      <Confirm open={ask === "dnc"} title="Mark Do Not Contact?" danger busy={busy} action="Mark DNC" onClose={() => setAsk(null)}
        onConfirm={() => run(() => markDnc(id))} body="This address is suppressed at once and the Sheet is updated. It can never be mailed again." />
      <Confirm open={ask === "forget"} title="Forget this lead?" danger busy={busy} action="Erase now" onClose={() => setAsk(null)}
        onConfirm={() => leadId && run(() => forgetLead(leadId))} body="Deletes the lead, its emails and replies (DPDP / GDPR). Only an irreversible fingerprint stays so the person is never mailed again." />
    </div>
  );
}
