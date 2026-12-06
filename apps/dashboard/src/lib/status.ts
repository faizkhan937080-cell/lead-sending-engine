import { GATE } from "./health";

/** Mailbox status wording (SD14). One job: the label the fleet screen shows. */
export function statusLabel(status: string, warmupDay: number): string {
  if (status === "WARMUP") return `WARMUP Day ${warmupDay}/${GATE.days}`;
  return status;
}
export const statusTone = (status: string): "ok" | "warn" | "fail" | "mute" =>
  status === "ACTIVE" ? "ok" : status === "AUTH_PAUSED" || status === "AUTO_PAUSED" ? "fail" : status === "THROTTLE_COOLDOWN" ? "warn" : status === "STANDBY" ? "mute" : "warn";
