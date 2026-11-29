/** 30-minute reply SLA (SD13). One job: colour band for how long a reply has waited. */
export type SlaBand = "green" | "amber" | "red";

export function slaBand(waitedMinutes: number): SlaBand {
  if (waitedMinutes < 15) return "green";
  return waitedMinutes <= 30 ? "amber" : "red";
}

export const minutesSince = (from: Date | string, now = new Date()): number =>
  Math.max(0, Math.floor((now.getTime() - new Date(from).getTime()) / 60_000));
