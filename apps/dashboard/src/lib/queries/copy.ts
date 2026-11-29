/** Screen 4 data (B6, C7, CQ9, L6). One job: angle leaderboard, COPY_ERROR queue, verified proof. */
import { withTenant } from "../db/tx";

export async function loadCopy(tenant: string) {
  return withTenant(tenant, async (c) => {
    const angles = (await c.query(
      "SELECT angle_id, sum(sent_count)::int AS sent, sum(positive_replies)::int AS positive, sum(negative_optouts)::int AS optouts, " +
        "sum(booked_calls)::int AS booked, sum(pipeline_usd)::float AS pipeline, bool_or(status = 'RETIRED') AS retired " +
        "FROM copy_brain_stats GROUP BY angle_id LIMIT 50")).rows;
    const errors = (await c.query(
      "SELECT m.id, m.touch_number, m.lead_id, m.sender_id, l.company_name FROM outreach_messages m JOIN leads l ON l.id = m.lead_id " +
        "WHERE m.status = 'COPY_ERROR' ORDER BY m.id DESC LIMIT 50")).rows;
    return { angles, errors };
  }, true);
}

/** CQ9: the verified-proof view reads the owner file on the server; unverified rows are never shown as proof. */
export type Study = { industry: string; peer: string; result: string };
export function verifiedStudies(raw: unknown): Study[] {
  if (!raw || typeof raw !== "object") return [];
  return Object.entries(raw as Record<string, unknown>).flatMap(([industry, rows]) =>
    (Array.isArray(rows) ? rows : [])
      .filter((r) => r && r.verified === true && r.peer && r.result)
      .map((r) => ({ industry, peer: String(r.peer).slice(0, 80), result: String(r.result).slice(0, 100) })),
  );
}
