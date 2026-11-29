/** Horizontal bars. One job: show a {label: number} breakdown without any chart library. */
export function Bars({ data, unit = "" }: { data: Record<string, number>; unit?: string }) {
  const rows = Object.entries(data).sort((a, b) => b[1] - a[1]).slice(0, 12);
  const max = Math.max(1, ...rows.map((r) => r[1]));
  if (!rows.length) return <p className="py-4 text-center text-sm text-mute">No data yet</p>;
  return (
    <ul className="space-y-2">
      {rows.map(([label, n]) => (
        <li key={label}>
          <div className="mb-0.5 flex justify-between gap-2 text-xs"><span className="truncate">{label}</span><span className="text-mute">{n}{unit}</span></div>
          <div className="h-2 rounded bg-ink/5"><div className="h-2 rounded bg-blue" style={{ width: `${(100 * n) / max}%` }} /></div>
        </li>
      ))}
    </ul>
  );
}

/** 14-day inbox-placement trend as a tiny line (values 0..100). */
export function Spark({ values }: { values: number[] }) {
  if (values.length < 2) return <span className="text-xs text-mute">no tests</span>;
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * 80},${24 - (Math.min(100, Math.max(0, v)) / 100) * 22}`).join(" ");
  return <svg width="84" height="26" viewBox="-2 -1 84 26" aria-label="14-day placement trend"><polyline points={pts} fill="none" stroke="#0071E3" strokeWidth="2" strokeLinejoin="round" /></svg>;
}
