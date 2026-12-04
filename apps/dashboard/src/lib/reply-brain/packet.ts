/** Context packet (PR #39, RB3). One job: the full chronology packet Claude sees (and the owner can copy): profile, audit, offer, thread, stage, bot %, persona. */
export type PacketIn = {
  persona: { name: string | null; mailbox: string | null };
  lead: { company_name?: string | null; full_name?: string | null; signal_category?: string | null; audit_fact?: string | null; deal_stage?: string | null; lead_score?: number | null } | null;
  thread: { label: string; from: string | null; subject: string; body: string }[];
  botPct: number | null;
};
const OFFERS: Record<string, string> = { SLOW_SITE: "Website speed fixes", NO_SSL: "SSL and security fix", NO_MOBILE: "Mobile-friendly redesign", OLD_DESIGN: "Website refresh" };

/** E1 -> Replied, FU2 -> Replied. `touch` is the highest SENT touch (below 100) before the reply. */
export const stageLabel = (touch: number | null | undefined) => (!touch ? "New" : touch <= 1 ? "E1 → Replied" : `FU${touch - 1} → Replied`);
export const stageOf = (thread: { label: string; kind?: string }[]) => {
  const n = thread.filter((m) => m.label === "Email 1" || m.label.startsWith("Follow-up")).length;
  return stageLabel(n);
};

export function formatPacket(p: PacketIn): string {
  const l = p.lead ?? {};
  const offer = OFFERS[String(l.signal_category ?? "").toUpperCase()] ?? (l.signal_category ? String(l.signal_category).replaceAll("_", " ").toLowerCase() : "none matched");
  return [
    "== SENDER PERSONA (pinned) ==", `Name: ${p.persona.name ?? "unknown"}`, `Mailbox: ${p.persona.mailbox ?? "unassigned"} (reply from this mailbox only, sign with this first name)`,
    "== COMPANY PROFILE ==", `Company: ${l.company_name ?? "unknown"}`, `Contact: ${l.full_name ?? "unknown"}`, `Deal stage: ${l.deal_stage ?? "none"}  Lead score: ${l.lead_score ?? "n/a"}`,
    "== AUDIT SIGNALS ==", String(l.audit_fact ?? "none recorded").slice(0, 400), "== MATCHED OFFER ==", offer,
    "== STAGE ==", stageOf(p.thread), "== BOT PROBABILITY ==", `${p.botPct ?? 0}%`,
    "== CHRONOLOGY (oldest first) ==",
    ...p.thread.map((m, i) => `[${i + 1}] ${m.label} | from ${m.from ?? "unknown"} | subject: ${m.subject || "(none)"}\n${m.body.slice(0, 1200)}`),
  ].join("\n");
}
