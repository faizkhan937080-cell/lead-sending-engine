"use client";
/** Reply list (SD2, SD13). One job: rows with SLA badge, checkboxes, bulk Tag / Archive / Mark DNC, and the drawer. */
import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { archiveItems, markDncMany, tagItems } from "@/actions/inbox";
import { Confirm } from "./Modal";
import { TimelineDrawer } from "./TimelineDrawer";
import { STATE_LABEL, type SlaState } from "@/lib/sla";
import { BotActions } from "./BotActions";
import { BotRing, type Evidence } from "./BotRing";
import { stageLabel } from "@/lib/reply-brain/packet";
import { Chip, Empty } from "./ui";

export type Row = { id: number; lead_id: number | null; intent_class: string; tag: string | null; waited: number; band: "green" | "amber" | "red"; state: SlaState; preview: string | null; full_name: string | null; company_name: string | null;
  mailbox: string | null; last_touch: number | null; bot_probability: number | null; bot_type: string | null; bot_evidence: Evidence; has_referral: boolean; referral_name: string | null };
const BAND = { green: "chip-ok", amber: "chip-warn", red: "chip-fail" } as const;
const TAGS = ["HOT", "PRICING", "AUDIT", "FOLLOW_UP", "LATER", "NOT_INTERESTED"];
const STATE_CLASS: Record<SlaState, string> = { WAITING: "chip-warn", BREACHED: "chip-fail", REPLIED: "chip-ok", LOCKED: "chip" };

export function InboxList({ rows }: { rows: Row[] }) {
  const router = useRouter();
  const [picked, setPicked] = useState<number[]>([]);
  const [open, setOpen] = useState<number | null>(null);
  const [dnc, setDnc] = useState(false);
  const [note, setNote] = useState("");
  const [busy, start] = useTransition();
  const after = (code: string) => { setNote(code.replaceAll("_", " ").toLowerCase()); setPicked([]); router.refresh(); };
  const bulk = (fn: () => Promise<{ code: string }>) => start(async () => { after((await fn()).code); setDnc(false); });
  if (!rows.length) return <Empty>Nothing here right now.</Empty>;
  return (
    <div className="space-y-3">
      <div className="glass flex flex-wrap items-center gap-2 p-2 text-sm">
        <span className="px-2 text-mute">{picked.length} selected</span>
        <select className="field min-h-[36px] w-auto py-0 text-xs" defaultValue="" disabled={!picked.length || busy} aria-label="Tag"
          onChange={(e) => e.target.value && bulk(() => tagItems(picked, e.target.value))}>
          <option value="" disabled>Tag</option>{TAGS.map((t) => <option key={t}>{t}</option>)}
        </select>
        <button className="btn-ghost min-h-[36px] px-3" disabled={!picked.length || busy} onClick={() => bulk(() => archiveItems(picked))}>Archive</button>
        <button className="btn-ghost min-h-[36px] px-3" disabled={!picked.length || busy} onClick={() => setDnc(true)}>Mark DNC</button>
        {note && <span className="text-xs text-mute" role="status">{note}</span>}
      </div>
      <ul className="space-y-2">
        {rows.map((r) => (
          <li key={r.id} className="glass flex flex-wrap items-start gap-3 p-3">
            <input type="checkbox" className="mt-1 h-5 w-5" aria-label={`Select reply ${r.id}`} checked={picked.includes(r.id)}
              onChange={(e) => setPicked((p) => (e.target.checked ? [...p, r.id] : p.filter((x) => x !== r.id)))} />
            <button className="min-w-0 flex-1 text-left" onClick={() => setOpen(r.id)}>
              <div className="flex flex-wrap items-center gap-1.5">
                <span className={`chip ${BAND[r.band]}`}>{r.waited}m</span>
                <span className={`chip ${STATE_CLASS[r.state]}`}>{STATE_LABEL[r.state]}</span>
                {r.mailbox && <Chip>via {r.mailbox}</Chip>}<Chip tone="ok">{stageLabel(r.last_touch)}</Chip><Chip tone="ok">{r.intent_class}</Chip>{r.tag && <Chip>{r.tag}</Chip>}
                <span className="truncate text-sm font-medium">{r.company_name ?? r.full_name ?? "Unknown sender"}</span>
              </div>
              <p className="mt-1 line-clamp-2 break-words text-sm text-mute">{r.preview}</p>
            </button>
            <BotRing p={r.bot_probability} type={r.bot_type} evidence={r.bot_evidence} />
            <BotActions id={r.id} bot={r.intent_class === "BOT"} probability={r.bot_probability} referral={r.has_referral ? r.referral_name || "-" : null} />
          </li>
        ))}
      </ul>
      {open !== null && <TimelineDrawer id={open} onClose={() => setOpen(null)} onDone={(c) => { setOpen(null); after(c); }} />}
      <Confirm open={dnc} title="Mark selected as Do Not Contact?" danger busy={busy} action="Mark DNC" onClose={() => setDnc(false)} onConfirm={() => bulk(() => markDncMany(picked))}
        body="Each address is suppressed at once and can never be mailed again." />
    </div>
  );
}
