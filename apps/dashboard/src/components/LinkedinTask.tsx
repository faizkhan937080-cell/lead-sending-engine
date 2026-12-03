"use client";
/** LinkedIn manual task card (C4). One job: a to-do for leads scored 85+, ticked off by hand. */
import { useTransition } from "react";
import { linkedinDone } from "@/actions/crm";

export function LinkedinTask({ id, name }: { id: number; name: string }) {
  const [busy, start] = useTransition();
  return (
    <li className="flex items-center justify-between gap-2 rounded-xl bg-slate-50 p-3">
      <span className="min-w-0 truncate text-sm">Send a LinkedIn note to {name}</span>
      <button className="btn-ghost min-h-[36px] shrink-0 px-3" disabled={busy} onClick={() => start(async () => { await linkedinDone(id); })}>Done</button>
    </li>
  );
}
