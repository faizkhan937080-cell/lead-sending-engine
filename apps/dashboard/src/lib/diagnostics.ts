/** 8-check diagnostics bar (DS1, SD19, MA8). One job: turn plain numbers into 8 green/amber/red checks. */
export type Level = "ok" | "warn" | "fail";
export type DiagInput = {
  guardOk: boolean | null; complianceOk: boolean | null; badCountry: number;
  bouncePct: number; spamPct: number | null; heartbeatMin: number | null;
  syncAgeHours: number | null; deadLetterPct: number; driveOk: boolean | null;
  dncLag: number; dncAgeHours: number | null; authPaused: number; incubating: number;
};
export type Check = { id: string; code: string; label: string; level: Level; detail: string; href: string };

const flag = (v: boolean | null): Level => (v === null ? "warn" : v ? "ok" : "fail");
const worst = (...l: Level[]): Level => (l.includes("fail") ? "fail" : l.includes("warn") ? "warn" : "ok");

export function evaluate(i: DiagInput): Check[] {
  const compliance = worst(flag(i.complianceOk), i.badCountry > 0 ? "fail" : "ok");
  const deliver = worst(i.bouncePct >= 2 ? "fail" : "ok", i.spamPct === null ? "warn" : i.spamPct >= 0.1 ? "fail" : "ok");
  const beat: Level = i.heartbeatMin === null ? "warn" : i.heartbeatMin < 30 ? "ok" : "fail";
  const sync: Level = i.syncAgeHours === null ? "warn" : worst(i.syncAgeHours >= 24 ? "fail" : "ok", i.deadLetterPct >= 5 ? "fail" : "ok");
  const dnc: Level = i.dncLag === 0 ? "ok" : i.dncAgeHours !== null && i.dncAgeHours < 30 ? "ok" : "warn";
  const mk = (id: string, code: string, label: string, level: Level, detail: string, href: string): Check => ({ id, code, label, level, detail, href });
  return [
    mk("guard", "L2", "Safety guard integrity", flag(i.guardOk), i.guardOk ? "Hash matches the approved value" : i.guardOk === null ? "Not reported yet" : "Hash differs from the approved value", "/"),
    mk("compliance", "M1/M4/B1", "Compliance", compliance, i.badCountry ? `${i.badCountry} lead(s) outside US/IN/UK` : i.complianceOk ? "Footer address set, countries allowed" : "Business address missing", "/records"),
    mk("deliver", "D1", "Bounce and spam", deliver, `Bounce ${i.bouncePct.toFixed(2)}% (limit 2%), spam ${i.spamPct === null ? "no data" : i.spamPct.toFixed(2) + "%"} (limit 0.10%)`, "/fleet"),
    mk("heartbeat", "R5", "Runner heartbeat", beat, i.heartbeatMin === null ? "No runner activity seen" : `Last activity ${i.heartbeatMin} min ago`, "/"),
    mk("sync", "S7", "Sheet sync", sync, i.syncAgeHours === null ? "Never synced" : `Synced ${Math.round(i.syncAgeHours)} h ago, dead-letter ${i.deadLetterPct.toFixed(1)}%`, "/records"),
    mk("drive", "X6", "Drive access (3 resources)", flag(i.driveOk), i.driveOk ? "Sheet, Screenshots and Backups are editable" : i.driveOk === null ? "Could not be checked" : "A Drive resource is not editable", "/records"),
    mk("dnc", "A10", "Inbound suppression sync", dnc, i.dncLag ? `${i.dncLag} suppression row(s) not yet in the Sheet` : "Sheet is up to date", "/records"),
    mk("auth", "G4", "Mailbox auth", i.authPaused ? "fail" : "ok", `${i.authPaused} auth-paused, ${i.incubating} incubating`, "/fleet"),
  ];
}

export const allHealthy = (checks: Check[]): boolean => checks.every((c) => c.level === "ok");
