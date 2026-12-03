/** The 8 core health checks in detail (PR #31). One job: each check with its number, when it was last measured and what it means in plain words. */
import Link from "next/link";
import { EXPLAIN } from "@/lib/check-explain";
import { allHealthy, type Check } from "@/lib/diagnostics";
import { Chip, when } from "./ui";

const TONE = { ok: "ok", warn: "warn", fail: "fail" } as const;
const WORD = { ok: "OK", warn: "Check", fail: "Fix" } as const;

export function HealthChecks({ checks, checkedAt }: { checks: Check[]; checkedAt: Record<string, string | null> }) {
  const healthy = allHealthy(checks);
  return (
    <details open className="glass p-4">
      <summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-semibold tracking-tight">{healthy ? "All 8 systems healthy" : `${checks.filter((c) => c.level !== "ok").length} of 8 checks need attention`}</span>
        <Chip tone={healthy ? "ok" : "fail"}>{healthy ? "Healthy" : "Action needed"}</Chip>
      </summary>
      <ul className="mt-3 grid gap-2 sm:grid-cols-2">
        {checks.map((c) => (
          <li key={c.id} className="space-y-1 rounded-lg bg-white/60 p-3">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0 text-sm font-medium">{c.label} <span className="text-xs text-mute">{c.code}</span></div>
              <Chip tone={TONE[c.level]}>{WORD[c.level]}</Chip>
            </div>
            <div className="text-xs">{c.detail}</div>
            <div className="text-xs text-mute">Last checked: {when(checkedAt[c.id])}</div>
            <div className="text-xs text-mute">{EXPLAIN[c.id]?.what}</div>
            {c.level !== "ok" && <div className="text-xs">{EXPLAIN[c.id]?.fix} <Link href={c.href} className="font-medium text-blue">Inspect</Link></div>}
          </li>
        ))}
      </ul>
    </details>
  );
}
