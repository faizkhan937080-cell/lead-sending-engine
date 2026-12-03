/** Graduation gate progress (PR #26, rule from PR #23). One job: three meters and the exact reason a mailbox is still locked. */
import { GATE, graduation, type Health } from "@/lib/health";

function Meter({ label, value, goal, text }: { label: string; value: number; goal: number; text: string }) {
  return (
    <div>
      <div className="flex justify-between text-xs"><span>{label}</span><span className="text-mute">{text}</span></div>
      <div className="mt-0.5 h-1.5 rounded bg-ink/5"><div className="h-1.5 rounded bg-blue" style={{ width: `${Math.min(100, (100 * value) / goal)}%` }} /></div>
    </div>
  );
}

export function GraduationMeter({ h }: { h: Health }) {
  const g = graduation(h);
  return (
    <div className="space-y-2">
      <Meter label="Days" value={h.warmupDay} goal={GATE.days} text={`${h.warmupDay}/${GATE.days}`} />
      <Meter label="Checks" value={h.checks} goal={GATE.checks} text={`${h.checks}/${GATE.checks} over ${h.spanDays.toFixed(1)}d`} />
      <Meter label="Inbox rate" value={h.inboxPct ?? 0} goal={GATE.inbox} text={`${h.inboxPct === null ? "n/a" : `${h.inboxPct}%`} vs ${GATE.inbox}%`} />
      <p className="text-xs text-mute">{g.passed ? "All gates passed: moves to ACTIVE in the next warm-up round." : `Locked in WARMUP: ${g.reasons.join("; ")}.`}</p>
    </div>
  );
}
