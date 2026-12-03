"use client";
/** 7d / 30d trend (PR #26). One job: sends (blue) and replies (dark) per day as plain bars, no chart library. */
import { useState } from "react";

type Day = { day: string; sent: number; replies: number };

export function TrendBars({ days }: { days: Day[] }) {
  const [span, setSpan] = useState<7 | 30>(7);
  const rows = days.slice(-span);
  const max = Math.max(1, ...rows.map((d) => Math.max(d.sent, d.replies)));
  return (
    <div>
      <div className="mb-2 flex gap-2">
        {([7, 30] as const).map((n) => (
          <button key={n} className={`min-h-[36px] rounded-md px-3 text-xs font-medium ${span === n ? "bg-blue text-white" : "bg-ink/5"}`} onClick={() => setSpan(n)}>{n} days</button>
        ))}
        <span className="ml-auto self-center text-xs text-mute">sent {rows.reduce((a, d) => a + d.sent, 0)} / replies {rows.reduce((a, d) => a + d.replies, 0)}</span>
      </div>
      <div className="flex h-28 items-end gap-0.5" role="img" aria-label={`Sends and replies, last ${span} days`}>
        {rows.map((d) => (
          <div key={d.day} className="flex h-full min-w-0 flex-1 flex-col justify-end gap-px" title={`${d.day}: ${d.sent} sent, ${d.replies} replies`}>
            <div className="rounded-sm bg-ink" style={{ height: `${(100 * d.replies) / max}%` }} />
            <div className="rounded-sm bg-blue" style={{ height: `${(100 * d.sent) / max}%`, minHeight: d.sent ? 2 : 0 }} />
          </div>
        ))}
      </div>
    </div>
  );
}
