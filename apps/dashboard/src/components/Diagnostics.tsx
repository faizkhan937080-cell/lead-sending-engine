/** 8-check Diagnostics Bar (DS1, SD19). One job: one calm line when healthy, an open list with 1-click inspect when not. */
import Link from "next/link";
import { allHealthy, type Check } from "@/lib/diagnostics";

const LEVEL = { ok: "chip-ok", warn: "chip-warn", fail: "chip-fail" } as const;
const WORD = { ok: "OK", warn: "Check", fail: "Fix" } as const;

export function Diagnostics({ checks }: { checks: Check[] }) {
  const healthy = allHealthy(checks);
  const bad = checks.filter((c) => c.level !== "ok");
  return (
    <details open={!healthy} className={`glass p-4 ${healthy ? "" : "border-red/30"}`}>
      <summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-semibold tracking-tight">
          {healthy ? "All 8 Systems Healthy" : `${bad.length} of 8 checks need attention`}
        </span>
        <span className={`chip ${healthy ? "chip-ok" : "chip-fail"}`}>{healthy ? "Healthy" : "Action needed"}</span>
      </summary>
      <ul className="mt-3 grid gap-2 sm:grid-cols-2">
        {(healthy ? checks : [...bad, ...checks.filter((c) => c.level === "ok")]).map((c) => (
          <li key={c.id} className="flex items-start justify-between gap-2 rounded-lg bg-white/60 p-3">
            <div className="min-w-0">
              <div className="text-sm font-medium">{c.label} <span className="text-xs text-mute">{c.code}</span></div>
              <div className="text-xs text-mute">{c.detail}</div>
            </div>
            <div className="flex shrink-0 flex-col items-end gap-1">
              <span className={`chip ${LEVEL[c.level]}`}>{WORD[c.level]}</span>
              {c.level !== "ok" && <Link href={c.href} className="text-xs font-medium text-blue">Inspect</Link>}
            </div>
          </li>
        ))}
      </ul>
    </details>
  );
}
