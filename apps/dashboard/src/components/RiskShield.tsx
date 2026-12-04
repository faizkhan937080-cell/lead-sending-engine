"use client";
/** Risk & Regression Shield (PR #42). One job: a green pill when clear; otherwise each open alert with severity, category, time and actions. */
import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { ackRisk, rerunHealthCheck } from "@/actions/risk";
import type { RiskAlert } from "@/lib/queries/risk";
import { Chip, when } from "./ui";

const TONE = { CRITICAL: "fail", WARN: "warn", INFO: "mute" } as const;

export function RiskShield({ alerts }: { alerts: RiskAlert[] }) {
  const router = useRouter();
  const [note, setNote] = useState("");
  const [busy, start] = useTransition();
  const run = (fn: () => Promise<{ code: string }>) => start(async () => { setNote((await fn()).code.replaceAll("_", " ").toLowerCase()); router.refresh(); });
  const rerun = <button className="btn-ghost min-h-[36px] px-3 text-xs" disabled={busy} onClick={() => run(rerunHealthCheck)}>Re-run Health Check</button>;
  if (!alerts.length) return (
    <div className="flex flex-wrap items-center gap-2" aria-label="Risk Shield">
      <span className="inline-flex min-h-[32px] items-center gap-2 rounded-full border border-ok/40 bg-ok/10 px-3 text-xs font-semibold text-ok">
        <span className="h-2 w-2 rounded-full bg-ok" aria-hidden="true" />Risk Shield: All Invariants &amp; Runtime Checks Clear</span>
      {rerun}{note && <span className="text-xs text-mute" role="status">{note}</span>}
    </div>
  );
  const worst = alerts.some((a) => a.severity === "CRITICAL") ? "CRITICAL" : "WARN";
  return (
    <section className={`glass space-y-2 border p-3 ${worst === "CRITICAL" ? "border-red/50" : "border-amber-400/60"}`} aria-label="Risk Shield">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-sm font-semibold">Risk &amp; Regression Shield</h2><Chip tone={TONE[worst]}>{alerts.length} open</Chip>{rerun}
        {note && <span className="text-xs text-mute" role="status">{note}</span>}
      </div>
      <ul className="space-y-2">{alerts.map((a) => (
        <li key={a.id} className="rounded-xl bg-sub p-2 text-sm">
          <div className="flex flex-wrap items-center gap-1.5"><Chip tone={TONE[a.severity]}>{a.severity}</Chip><Chip>{a.category.replaceAll("_", " ")}</Chip>
            {a.status === "ACKNOWLEDGED" && <Chip tone="mute">Acknowledged</Chip>}<span className="font-medium">{a.title}</span></div>
          <p className="mt-1 break-words text-xs text-mute">{a.detail_safe} · first seen {when(a.first_seen_at)} · last seen {when(a.last_seen_at)}</p>
          {a.status === "OPEN" && <button className="btn-ghost mt-1 min-h-[32px] px-2 text-xs" disabled={busy} onClick={() => run(() => ackRisk(a.id))}>Acknowledge</button>}
        </li>))}
      </ul>
    </section>
  );
}
