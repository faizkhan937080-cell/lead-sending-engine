"use client";
/** Mini CRM board + table (C2, C7). One job: move deals between stages and set their value. */
import { useState, useTransition } from "react";
import { moveDeal, setDealValue } from "@/actions/crm";
import { Chip, Empty } from "./ui";

export type Deal = { id: number; full_name: string | null; company_name: string | null; deal_stage: string; amount: number | null; deal_currency: string; source_platform: string | null; angle: string | null };
const STAGES = ["INTERESTED", "CALL_BOOKED", "PROPOSAL", "WON", "LOST"];
const money = (n: number | null, cur: string) => (n === null ? "no value" : `${cur === "INR" ? "₹" : "$"}${n.toLocaleString(cur === "INR" ? "en-IN" : "en-US")}`);

function DealCard({ d }: { d: Deal }) {
  const [amount, setAmount] = useState(d.amount === null ? "" : String(d.amount));
  const [cur, setCur] = useState(d.deal_currency);
  const [busy, start] = useTransition();
  return (
    <div className="glass-solid space-y-2 p-3">
      <div className="truncate text-sm font-medium">{d.company_name ?? d.full_name ?? `Lead ${d.id}`}</div>
      <div className="flex flex-wrap gap-1"><Chip>{d.source_platform ?? "unknown source"}</Chip><Chip tone="ok">{d.angle ?? "no angle"}</Chip></div>
      <div className="text-xs text-mute">{money(d.amount, d.deal_currency)}</div>
      <div className="flex gap-1">
        <input className="field min-h-[36px] w-full px-2 text-xs" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} aria-label="Deal value" />
        <select className="field min-h-[36px] w-16 px-1 text-xs" value={cur} onChange={(e) => setCur(e.target.value)} aria-label="Currency"><option>USD</option><option>INR</option></select>
        <button className="btn-ghost min-h-[36px] px-2 text-xs" disabled={busy} onClick={() => start(async () => { await setDealValue(d.id, Number(amount), cur); })}>Save</button>
      </div>
      <select className="field min-h-[36px] text-xs" value={d.deal_stage} disabled={busy} aria-label="Stage" onChange={(e) => start(async () => { await moveDeal(d.id, e.target.value); })}>
        {STAGES.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
      </select>
    </div>
  );
}

export function DealBoard({ deals }: { deals: Deal[] }) {
  const [view, setView] = useState<"board" | "table">("board");
  if (!deals.length) return <Empty>No deals yet. Interested replies appear here once you move them in.</Empty>;
  return (
    <div className="space-y-3">
      <div className="flex gap-2">{(["board", "table"] as const).map((v) => <button key={v} className={view === v ? "btn-primary min-h-[36px] px-3" : "btn-ghost min-h-[36px] px-3"} onClick={() => setView(v)}>{v === "board" ? "Kanban" : "Table"}</button>)}</div>
      {view === "board" ? (
        <div className="flex gap-3 overflow-x-auto pb-2">
          {STAGES.map((s) => (
            <div key={s} className="w-64 shrink-0 space-y-2"><div className="text-xs font-semibold uppercase tracking-wide text-mute">{s.replace("_", " ")} {deals.filter((d) => d.deal_stage === s).length}</div>
              {deals.filter((d) => d.deal_stage === s).map((d) => <DealCard key={d.id} d={d} />)}</div>
          ))}
        </div>
      ) : (
        <div className="glass overflow-x-auto"><table className="w-full min-w-[520px]"><thead><tr><th className="th">Deal</th><th className="th">Stage</th><th className="th">Value</th><th className="th">Source</th><th className="th">Angle</th></tr></thead>
          <tbody>{deals.map((d) => <tr key={d.id} className="border-t border-ink/5"><td className="td">{d.company_name ?? d.full_name}</td><td className="td">{d.deal_stage.replace("_", " ")}</td><td className="td">{money(d.amount, d.deal_currency)}</td><td className="td">{d.source_platform ?? "-"}</td><td className="td">{d.angle ?? "-"}</td></tr>)}</tbody></table></div>
      )}
    </div>
  );
}
