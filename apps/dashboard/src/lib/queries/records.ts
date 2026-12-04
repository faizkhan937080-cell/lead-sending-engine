/** Screen 6 data (SD16, SD20, DS2). One job: suppression search, mirror status, audit log. */
import { withTenant } from "../db/tx";

export const PAGE = 50;

export async function loadSuppression(tenant: string, q: string, before?: number) {
  const like = `%${q.replace(/[\\%_]/g, "\\$&")}%`;
  return withTenant(tenant, async (c) => {
    const rows = (await c.query(
      "SELECT id, suppression_tier, scope, coalesce(email_lower, company_domain, left(email_sha256, 12) || '...') AS value, reason, created_at " +
        "FROM suppression_list WHERE ($1 = '' OR coalesce(email_lower, company_domain, email_sha256) ILIKE $2) AND ($3::bigint IS NULL OR id < $3) " +
        `ORDER BY id DESC LIMIT ${PAGE + 1}`, [q, like, before ?? null])).rows;
    return { rows: rows.slice(0, PAGE), next: rows.length > PAGE ? rows[PAGE - 1].id : null };
  }, true);
}

export async function loadAudit(tenant: string, before?: number) {
  return withTenant(tenant, async (c) => {
    const rows = (await c.query(
      "SELECT id, actor_email, action, target_id, metadata_json, created_at_utc FROM admin_audit_log WHERE ($1::bigint IS NULL OR id < $1) " +
        `ORDER BY id DESC LIMIT ${PAGE + 1}`, [before ?? null])).rows;
    return { rows: rows.slice(0, PAGE), next: rows.length > PAGE ? rows[PAGE - 1].id : null };
  }, true);
}

export async function loadMirror(tenant: string) {
  return withTenant(tenant, async (c) => {
    const r = (await c.query("SELECT coalesce((metrics_json->>'mirror_exported_at')::timestamptz, updated_at) AS updated_at, rollup_date_utc FROM dashboard_daily_rollups ORDER BY rollup_date_utc DESC LIMIT 1")).rows[0];
    const cmds = (await c.query("SELECT command, status, finished_at_utc FROM dashboard_commands ORDER BY id DESC LIMIT 8")).rows;
    return { exportedAt: r?.updated_at ?? null, configured: Boolean(process.env.SENDING_MIRROR_SHEET_ID), cmds };
  }, true);
}
