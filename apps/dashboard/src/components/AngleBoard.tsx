/** Copy Brain angle leaderboard (PR #26). One job: angle, sent, positive reply %, pipeline USD. */
type Angle = { angle_id: string; sent: number; positivePct: number; pipeline: number };

export function AngleBoard({ angles }: { angles: Angle[] }) {
  if (!angles.length) return <p className="py-4 text-center text-sm text-mute">No angle data yet</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead><tr className="text-xs text-mute"><th className="py-1 pr-2">Angle / offer</th><th className="px-2">Sent</th><th className="px-2">Positive %</th><th className="pl-2 text-right">Pipeline USD</th></tr></thead>
        <tbody>
          {angles.map((a) => (
            <tr key={a.angle_id} className="border-t border-ink/5"><td className="max-w-[10rem] truncate py-1.5 pr-2">{a.angle_id}</td><td className="px-2">{a.sent}</td><td className="px-2">{a.positivePct}%</td><td className="pl-2 text-right">{Math.round(a.pipeline || 0).toLocaleString("en-US")}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
