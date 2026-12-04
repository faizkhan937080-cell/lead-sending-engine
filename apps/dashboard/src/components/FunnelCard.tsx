/** Lead funnel and send volumes (PR #31). One job: how many leads sit in each stage, and what went out today vs all time. */
import { Stat } from "./ui";

type Sends = { warm: number; e1: number; fu: number };

export function FunnelCard({ funnel, today, all, capacityPct }: { funnel: readonly (readonly [string, number])[]; today: Sends; all: Sends; capacityPct: number }) {
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-3 gap-2 sm:grid-cols-5 lg:grid-cols-9">
        {funnel.map(([k, n]) => (
          <div key={k} className="glass p-2 text-center"><div className="text-lg font-semibold">{n.toLocaleString("en-US")}</div><div className="break-words text-[10px] font-medium text-mute">{k.replaceAll("_", " ")}</div></div>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Warm-Up Sent (peer)" value={`${today.warm} / ${all.warm}`} hint="today / all time" />
        <Stat label="Cold Email 1" value={`${today.e1} / ${all.e1}`} hint="today / all time" />
        <Stat label="Follow-ups" value={`${today.fu} / ${all.fu}`} hint="today / all time" />
        <Stat label="Fleet capacity used" value={`${capacityPct}%`} hint="today, active + warm-up" />
      </div>
    </div>
  );
}
