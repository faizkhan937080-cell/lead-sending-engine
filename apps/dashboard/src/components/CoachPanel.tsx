"use client";
/** Composer coach (PR #39, RB5). One job: 3-5 pointers, live quality ring, Compile / Polish with Undo, Deep Score. Claude only; no key = banner + copy packet. */
import { useEffect, useState, useTransition } from "react";
import { brainStatus, cancelAutoReply, copyPacket, deepScore, polish, runBrain } from "@/actions/reply-brain";
import { score, WEIGHTS } from "@/lib/reply-brain/score";
import { ScoreRing } from "./ScoreRing";

export type Pointer = { label: string; keys: string[] };
export const BASE_POINTERS: Pointer[] = [
  { label: "Answer their question first", keys: ["you asked", "to answer", "yes", "the short answer", "price", "cost"] },
  { label: "Name the matched fix or offer", keys: ["speed", "audit", "fix", "list", "call", "website"] },
  { label: "One clear next step", keys: ["?", "call", "reply", "send"] },
];
const NAMES: Record<string, string> = { question: "Question", pointers: "Pointers", spam: "Spam safety (L6)", brevity: "Brevity / tone", cta: "Single CTA", signature: "Signature" };

type Props = { id: number; body: string; setBody: (t: string) => void; question: string; senderName: string | null; pointers?: Pointer[]; packetText?: string; demo?: boolean };

export function CoachPanel({ id, body, setBody, question, senderName, pointers = BASE_POINTERS, packetText, demo }: Props) {
  const [ready, setReady] = useState<boolean | null>(null);
  const [list, setList] = useState<Pointer[]>(pointers);
  const [undo, setUndo] = useState<string | null>(null);
  const [deep, setDeep] = useState<number | null>(null);
  const [note, setNote] = useState(""), [queued, setQueued] = useState<number | null>(null);
  const [busy, start] = useTransition();
  useEffect(() => { brainStatus().then((s) => setReady(s.ready)).catch(() => setReady(false)); }, []);
  const s = score({ body, question, pointers: list, senderName });
  const pending = ready === false || demo;
  const copy = async () => { const text = packetText ?? (await copyPacket(id)).text; await navigator.clipboard.writeText(text).catch(() => undefined); setNote("Chronology packet copied. Paste it into Claude."); };
  const brain = (fn: () => Promise<void>) => start(async () => { setNote(""); await fn(); });
  return (
    <section className="space-y-2 rounded-xl border border-line bg-sub p-3" aria-label="Reply coach">
      <div className="flex items-center gap-3"><ScoreRing value={s.total} /><div className="min-w-0 flex-1"><p className="text-sm font-semibold">Reply quality{deep !== null ? ` · Claude deep score ${deep}%` : ""}</p>
        <p className="text-xs text-mute">{Object.entries(s.parts).map(([k, v]) => `${NAMES[k]} ${v}/${WEIGHTS[k as keyof typeof WEIGHTS]}`).join(" · ")}</p></div></div>
      <ul className="list-inside list-disc space-y-0.5 text-xs">{list.slice(0, 5).map((p) => <li key={p.label} className={p.keys.some((k) => body.toLowerCase().includes(k)) ? "text-ok" : ""}>{p.label}</li>)}</ul>
      {pending && <div className="rounded-lg border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-200" role="note">
        Claude Brain Key Pending — Set ANTHROPIC_API_KEY <button className="btn-ghost ml-1 min-h-[32px] px-2 text-xs" onClick={copy}>Copy Full Chronology Packet for Claude</button></div>}
      <div className="flex flex-wrap gap-2">
        <button className="btn-ghost min-h-[36px] px-3 text-xs" disabled={busy || !body.trim() || pending} onClick={() => brain(async () => { const r = await polish(id, body); if ("text" in r && r.text) { setUndo(body); setBody(r.text); } else setNote("Polish failed"); })}>Compile / Polish with Claude Brain</button>
        {undo !== null && <button className="btn-ghost min-h-[36px] px-3 text-xs" onClick={() => { setBody(undo); setUndo(null); }}>Undo</button>}
        <button className="btn-ghost min-h-[36px] px-3 text-xs" disabled={busy || !body.trim() || pending} onClick={() => brain(async () => { const r = await deepScore(id, body); if ("score" in r && r.score !== undefined) setDeep(r.score); else setNote("Deep score failed"); })}>Deep Score with Claude Brain</button>
        <button className="btn-ghost min-h-[36px] px-3 text-xs" disabled={busy || pending} onClick={() => brain(async () => { const r = await runBrain(id); if ("draft" in r && r.draft) { setUndo(body); setBody(r.draft); if (r.pointers?.length) setList(r.pointers); setQueued("queueId" in r && r.queueId ? r.queueId : null); setNote(r.code === "AUTO_REPLY_QUEUED" ? "Claude Auto-Reply queued. Cancel within 2 minutes." : `Auto-Draft only: ${(r.failed ?? []).join("; ")}`); } else setNote(r.code.replaceAll("_", " ").toLowerCase()); })}>Draft with Claude Brain</button>
      </div>
      {queued !== null && <button className="btn min-h-[36px] px-3 text-xs" onClick={() => start(async () => { const r = await cancelAutoReply(queued); setNote(r.code === "AUTO_REPLY_CANCELLED" ? "Auto-reply cancelled." : "Too late: it was already released."); setQueued(null); })}>Cancel auto-reply (2 min window)</button>}
      {note && <p className="text-xs text-mute" role="status">{note}</p>}
    </section>
  );
}
