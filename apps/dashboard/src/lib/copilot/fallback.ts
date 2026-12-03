/** Always-on Copilot answer (PR #33). One job: a clear status summary from the snapshot when no AI key works. No network, cannot fail. */
import type { Snapshot } from "./snapshot";

export const isHinglish = (t: string): boolean => /[ऀ-ॿ]|\b(kya|hai|hain|abhi|aaj|kitna|kitni|nahi|mein|ka|ki|ko|bata|batao|kaise|kab|koi|sab|status kya)\b/i.test(t);

export function summary(s: Snapshot, hi: boolean): string {
  const bad = s.checks.filter((c) => c.level !== "ok");
  const stages: Record<string, number> = {};
  for (const m of s.fleet) stages[m.stage.startsWith("WARMUP") ? "WARMUP" : m.stage] = (stages[m.stage.startsWith("WARMUP") ? "WARMUP" : m.stage] ?? 0) + 1;
  const paused = s.fleet.filter((m) => ["AUTH_PAUSED", "AUTO_PAUSED", "PAUSED"].includes(m.status)).map((m) => `${m.mailbox} (${m.status})`);
  const stageText = Object.entries(stages).map(([k, v]) => `${k} ${v}`).join(", ") || (hi ? "koi mailbox nahi" : "no mailboxes");
  const next = s.fleet.filter((m) => m.status === "WARMUP").sort((a, b) => b.warmup_day - a.warmup_day)[0];
  const sending = s.flags.GLOBAL_SEND_ENABLED ? "ON" : "OFF";
  if (hi) return [
    `Sending ${sending}, DRY_RUN ${s.flags.DRY_RUN ? "on" : "off"}, APPROVAL_MODE ${s.flags.APPROVAL_MODE ? "on" : "off"}.`,
    bad.length ? `${bad.length} check dhyan maangte hain: ${bad.map((c) => c.check).join(", ")}.` : "Saare 8 health check theek hain.",
    `Mailboxes: ${stageText}. ${paused.length ? `Pause mein: ${paused.join(", ")}.` : "Koi mailbox spam ya pause mein nahi."}`,
    next ? `Graduation ke sabse kareeb: ${next.mailbox}, day ${next.warmup_day}/14. ${next.graduation.passed ? "Sab gates pass." : `Baaki: ${next.graduation.still_needed.join("; ")}.`}` : "Abhi koi mailbox warm-up mein nahi.",
    `Leads: ${s.leads.Total} total, ${s.leads.NEW ?? 0} NEW, ${s.leads.APPROVED ?? 0} APPROVED, ${s.leads.REPLIED ?? 0} replied. Aaj cold Email 1: ${s.sends.today.e1}, warm-up: ${s.sends.today.warm}.`,
    `Replies pending: ${(s.replies as any).pending ?? 0}, 30 min se zyada: ${(s.replies as any).over_30m ?? 0}.`,
    s.backup ? `Last backup ${s.backup.verified ? "verified" : "unverified"}, agla ${s.backup.next_in_hours === null ? "jald" : `${Math.round(s.backup.next_in_hours)} ghante mein`}.` : "Abhi tak backup nahi hua.",
  ].join("\n");
  return [
    `Sending ${sending}, DRY_RUN ${s.flags.DRY_RUN ? "on" : "off"}, APPROVAL_MODE ${s.flags.APPROVAL_MODE ? "on" : "off"}.`,
    bad.length ? `${bad.length} check(s) need attention: ${bad.map((c) => c.check).join(", ")}.` : "All 8 health checks are fine.",
    `Mailboxes: ${stageText}. ${paused.length ? `Paused: ${paused.join(", ")}.` : "No mailbox is in spam or pause."}`,
    next ? `Closest to graduation: ${next.mailbox}, day ${next.warmup_day}/14. ${next.graduation.passed ? "All gates passed." : `Still needed: ${next.graduation.still_needed.join("; ")}.`}` : "No mailbox is warming up right now.",
    `Leads: ${s.leads.Total} total, ${s.leads.NEW ?? 0} NEW, ${s.leads.APPROVED ?? 0} APPROVED, ${s.leads.REPLIED ?? 0} replied. Today: ${s.sends.today.e1} cold Email 1, ${s.sends.today.warm} warm-up.`,
    `Replies pending: ${(s.replies as any).pending ?? 0}, over 30 min: ${(s.replies as any).over_30m ?? 0}.`,
    s.backup ? `Last backup ${s.backup.verified ? "verified" : "not verified"}, next in about ${s.backup.next_in_hours === null ? "?" : Math.round(s.backup.next_in_hours)} h.` : "No backup yet.",
  ].join("\n");
}
