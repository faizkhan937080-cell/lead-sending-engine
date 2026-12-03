"use client";
/** Deal stage (PR #27). One job: move this lead through the mini CRM from the drawer (audited). */
import { useState, useTransition } from "react";
import { moveDeal } from "@/actions/crm";

const STAGES = ["INTERESTED", "CALL_BOOKED", "PROPOSAL", "WON", "LOST"];

export function StagePicker({ leadId, stage }: { leadId: number; stage: string | null }) {
  const [value, setValue] = useState(stage ?? "");
  const [busy, start] = useTransition();
  return (
    <label className="block text-xs font-semibold uppercase tracking-wide text-mute">Deal stage
      <select className="field mt-1 min-h-[40px] text-sm font-normal normal-case" value={value} disabled={busy}
        onChange={(e) => { const v = e.target.value; setValue(v); start(async () => { await moveDeal(leadId, v); }); }}>
        <option value="" disabled>Not set</option>
        {STAGES.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
      </select>
    </label>
  );
}
