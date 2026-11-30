/** Screen 4 data (B6, C7, CQ9, L6). One job: angle leaderboard, COPY_ERROR queue, verified proof. */
import { withTenant } from "../db/tx";

export async function loadCopy(tenant: string) {
  return withTenant(tenant, async (c) => {
    const angles = (await c.query(
      "SELECT angle_id, sum(sent_count)::int AS sent, sum(positive_replies)::int AS positive, sum(negative_optouts)::int AS optouts, " +
        "sum(booked_calls)::int AS booked, sum(pipeline_usd)::float AS pipeline, bool_or(status = 'RETIRED') AS retired " +
        "FROM copy_brain_stats GROUP BY angle_id LIMIT 50")).rows;
    const errors = (await c.query(
      "SELECT m.id, m.touch_number, m.lead_id, m.sender_id, m.copy_error_reason, l.company_name FROM outreach_messages m JOIN leads l ON l.id = m.lead_id " +
        "WHERE m.status = 'COPY_ERROR' ORDER BY m.id DESC LIMIT 50")).rows;
    return { angles, errors };
  }, true);
}

/** L6 reason codes -> plain words for Screen 4. Unknown or missing codes fall back to the generic text. */
const REASONS: Record<string, string> = {
  spam_word: "A banned spam word is in the email.",
  word_count: "The email is outside the 40-85 word range.",
  link_in_email_1: "Email 1 contains a link or HTML (not allowed).",
  link_or_html: "A link or HTML is in the email.",
  leftover_placeholder: "A placeholder like {name} was left in the text.",
  blank_or_bad_name: "The greeting has a blank or invalid name.",
  domain_not_allowed: "A website name appears where it is not allowed.",
  emoji: "An emoji is in the email.",
  exclamation: "An exclamation mark is in the email.",
  fake_re_on_email_1: "Email 1 subject starts with Re:/Fwd: (not allowed).",
  followup_subject_not_re: "The follow-up subject must be Re: of the first subject.",
  empty_subject: "The subject is empty (first email missing?).",
  f1_generic_opener: "Email 1 opens with a generic line.",
};
export function reasonText(code: unknown): string {
  const parts = String(code ?? "").split(",").map((c) => c.trim()).filter(Boolean);
  if (!parts.length) return "Blocked by the render guard (L6). The exact reason was not recorded for this older row.";
  return parts.map((c) => REASONS[c] ?? `Render guard rule: ${c.slice(0, 40)}`).join(" ");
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
