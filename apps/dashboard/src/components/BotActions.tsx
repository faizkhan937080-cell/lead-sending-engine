"use client";
/** Bot row buttons (PR #38, BOT5). One job: Confirm Bot / Mark as Human, and the 1-click Approve Referred Contact card. */
import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { approveReferred, confirmBot, markHuman } from "@/actions/inbox";

export function BotActions({ id, bot, probability, referral }: { id: number; bot: boolean; probability: number | null; referral?: string | null }) {
  const router = useRouter();
  const [note, setNote] = useState("");
  const [busy, start] = useTransition();
  const run = (fn: () => Promise<{ code: string }>) => start(async () => { setNote((await fn()).code.replaceAll("_", " ").toLowerCase()); router.refresh(); });
  const possible = !bot && (probability ?? 0) >= 50;
  if (!bot && !possible) return null;
  return (
    <div className="flex w-full flex-wrap items-center gap-2 pl-8 text-xs" onClick={(e) => e.stopPropagation()}>
      {bot ? <button className="btn-ghost min-h-[36px] px-3" disabled={busy} onClick={() => run(() => markHuman(id))}>Mark as Human</button>
        : <button className="btn-ghost min-h-[36px] px-3" disabled={busy} onClick={() => run(() => confirmBot(id))}>Confirm Bot</button>}
      {referral && <button className="btn min-h-[36px] px-3" disabled={busy} onClick={() => run(() => approveReferred(id))}>Approve Referred Contact{referral !== "-" ? `: ${referral}` : ""}</button>}
      {note && <span className="text-mute" role="status">{note}</span>}
    </div>
  );
}
