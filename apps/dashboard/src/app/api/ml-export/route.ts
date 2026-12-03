/** /api/ml-export (PR #34). GET: the anonymized ML dataset as JSONL (hashes and categories only, never an email, name or text). */
import { NextResponse } from "next/server";
import { AuthError } from "@/lib/auth/cf-jwt";
import { currentActor } from "@/lib/auth/current";
import { withTenant } from "@/lib/db/tx";

export const dynamic = "force-dynamic";
const SQL = {
  ml_outreach_outcomes: "SELECT schema_version, event_type, entity_hash, geo_pool, signal_type, copy_angle, template_version, word_count, send_hour_utc, send_day_of_week, sender_warmup_day, sender_health_score, placement_outcome, bounced, reply_category, reply_latency_mins, deal_stage, pipeline_usd, recorded_at FROM ml_outreach_outcomes ORDER BY id LIMIT 50000",
  ml_deliverability_snapshots: "SELECT schema_version, sender_hash, provider_type, warmup_day, daily_cap, sent_count, rescue_count, inbox_rate, spam_rate, bounce_rate_14d, auth_errors, auto_paused, pause_reason, recorded_at FROM ml_deliverability_snapshots ORDER BY id LIMIT 50000",
  ml_human_feedback: "SELECT schema_version, source, context_category, action_taken, template_used, was_edited, rating, metadata_json, recorded_at FROM ml_human_feedback ORDER BY id LIMIT 50000",
} as const;

export async function GET() {
  try {
    const actor = await currentActor();
    const lines = await withTenant(actor.tenant, async (c) => {
      const out: string[] = [];
      for (const [table, sql] of Object.entries(SQL)) for (const row of (await c.query(sql)).rows) out.push(JSON.stringify({ table, ...row }));
      return out;
    }, true);
    return new NextResponse(lines.join("\n") + (lines.length ? "\n" : ""), { headers: { "Content-Type": "application/x-ndjson", "Content-Disposition": 'attachment; filename="ml-dataset.jsonl"', "Cache-Control": "no-store" } });
  } catch (err) {
    const status = err instanceof AuthError ? err.status : 500;
    return NextResponse.json({ error: status === 500 ? "ERROR" : "DENIED" }, { status });
  }
}
