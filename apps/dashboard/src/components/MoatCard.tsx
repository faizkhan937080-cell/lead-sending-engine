/** Data Learning & Moat card (PR #34). One job: labeled ML rows, growth, schema version, PII-free badge and the JSONL export. */
import type { Moat } from "@/lib/queries/ml-moat";
import { Chip, Stat } from "./ui";

export function MoatCard({ m }: { m: Moat }) {
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-3 gap-2">
        <Stat label="Labeled ML rows" value={m.total.toLocaleString("en-US")} hint="3 tables" />
        <Stat label="Last 7 days" value={`+${m.added7d.toLocaleString("en-US")}`} hint={m.growthPct === null ? "first week" : `${m.growthPct}% growth`} />
        <Stat label="Schema" value={`v${m.schema}`} hint="versioned" />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Chip tone={m.piiFree ? "ok" : "fail"}>{m.piiFree ? "PII-Free Verified" : "PII check failed"}</Chip>
        <a className="btn-ghost min-h-[36px] px-3 text-xs" href="/api/ml-export" download>Export ML Dataset (JSONL)</a>
      </div>
    </div>
  );
}
