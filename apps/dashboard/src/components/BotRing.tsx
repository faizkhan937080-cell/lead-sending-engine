/** Bot probability ring (PR #38, BOT5). One job: a small SVG ring (green <50, amber 50-94, red 95+) with an evidence popover. */
export type Evidence = { headers?: { name: string; value?: string; points: number }[]; body?: { type: string; proof: string }[]; rule?: string } | null;

export const botTone = (p: number) => (p >= 95 ? "#dc2626" : p >= 50 ? "#d97706" : "#16a34a");
export const botLabel = (p: number) => (p >= 95 ? "Confirmed bot" : p >= 50 ? "Possible bot" : "Human");

export function BotRing({ p, type, evidence, size = 36 }: { p: number | null; type?: string | null; evidence?: Evidence; size?: number }) {
  if (p === null || p === undefined) return null;
  const r = 14, len = 2 * Math.PI * r, v = Math.max(0, Math.min(100, Math.round(p)));
  const heads = evidence?.headers ?? [], body = evidence?.body ?? [];
  return (
    <details className="relative shrink-0" onClick={(e) => e.stopPropagation()}>
      <summary className="flex cursor-pointer list-none items-center" aria-label={`Bot probability ${v} percent, ${botLabel(v)}`} title={`${botLabel(v)} ${v}%`}>
        <svg width={size} height={size} viewBox="0 0 36 36" role="img" aria-hidden="true">
          <circle cx="18" cy="18" r={r} fill="none" stroke="rgb(var(--c-line))" strokeWidth="4" />
          <circle cx="18" cy="18" r={r} fill="none" stroke={botTone(v)} strokeWidth="4" strokeLinecap="round" strokeDasharray={`${(len * v) / 100} ${len}`} transform="rotate(-90 18 18)" />
          <text x="18" y="21.5" textAnchor="middle" fontSize="10" fontWeight="700" fill="currentColor">{v}</text>
        </svg>
      </summary>
      <div className="glass absolute right-0 z-20 mt-1 w-64 space-y-1 p-3 text-xs shadow-lg">
        <p className="font-semibold">{botLabel(v)} · {v}%{type && type !== "NONE" ? ` · ${type.replace("BOT_", "").replaceAll("_", " ")}` : ""}</p>
        {evidence?.rule && <p className="text-mute">Rule: {evidence.rule.replaceAll("_", " ").toLowerCase()}</p>}
        {heads.map((h, i) => <p key={`h${i}`}>Header {h.name} <span className="text-mute">+{h.points}</span></p>)}
        {body.map((b, i) => <p key={`b${i}`}>Body {b.type.replaceAll("_", " ").toLowerCase()}: {b.proof}</p>)}
        {!heads.length && !body.length && <p className="text-mute">No automated-mail proof found. Reply speed is never used.</p>}
      </div>
    </details>
  );
}
