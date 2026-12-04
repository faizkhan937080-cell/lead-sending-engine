/** Quality score ring (PR #39, RB5). One job: a live 0-100 SVG ring (red <50, amber 50-84, green 85+). */
export const scoreTone = (n: number) => (n >= 85 ? "#16a34a" : n >= 50 ? "#d97706" : "#dc2626");

export function ScoreRing({ value, size = 64, label = "Quality" }: { value: number; size?: number; label?: string }) {
  const r = 28, len = 2 * Math.PI * r, v = Math.max(0, Math.min(100, Math.round(value)));
  return (
    <svg width={size} height={size} viewBox="0 0 70 70" role="img" aria-label={`${label} score ${v} out of 100`}>
      <circle cx="35" cy="35" r={r} fill="none" stroke="rgb(var(--c-line))" strokeWidth="7" />
      <circle cx="35" cy="35" r={r} fill="none" stroke={scoreTone(v)} strokeWidth="7" strokeLinecap="round" strokeDasharray={`${(len * v) / 100} ${len}`} transform="rotate(-90 35 35)" />
      <text x="35" y="40" textAnchor="middle" fontSize="19" fontWeight="700" fill="currentColor">{v}%</text>
    </svg>
  );
}
