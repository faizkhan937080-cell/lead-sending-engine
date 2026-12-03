/** 30-minute reply SLA (SD13). One job: colour band for how long a reply has waited. */
export type SlaBand = "green" | "amber" | "red";

export function slaBand(waitedMinutes: number): SlaBand {
  if (waitedMinutes < 15) return "green";
  return waitedMinutes <= 30 ? "amber" : "red";
}

export const minutesSince = (from: Date | string, now = new Date()): number =>
  Math.max(0, Math.floor((now.getTime() - new Date(from).getTime()) / 60_000));

export type SlaState = "WAITING" | "BREACHED" | "REPLIED" | "LOCKED";
export const STATE_LABEL: Record<SlaState, string> = {
  WAITING: "Waiting on You", BREACHED: "SLA Breached", REPLIED: "Replied", LOCKED: "Human Handoff Locked",
};
/** One badge per reply: a locked lead wins, then a human reply, then the 30-minute clock. */
export function slaState(status: string, leadStatus: string | null, waitedMinutes: number): SlaState {
  if (leadStatus === "HUMAN_HANDOFF") return "LOCKED";
  if (status === "REPLIED_BY_HUMAN" || status === "SENT") return "REPLIED";
  return waitedMinutes > 30 ? "BREACHED" : "WAITING";
}
