/** First-Login Admin Lock (OS4). One job: the first allowed login becomes SUPER_ADMIN; later strangers are refused. */
import type { Tx } from "../db/tx";
import { writeAudit } from "../db/audit";
import { AuthError } from "./cf-jwt";

export type Role = "SUPER_ADMIN" | "SUBSCRIBER" | "COMMUNITY_FREE";
export type Access = "EXISTING" | "CLAIM" | "DENY";

export function decideAccess(o: { known: boolean; adminCount: number; email: string; allowed?: string }): Access {
  if (o.known) return "EXISTING";
  const allowed = (o.allowed || "").trim().toLowerCase();
  if (o.adminCount === 0 && (!allowed || allowed === o.email)) return "CLAIM";
  return "DENY";
}

const LOCK_KEY = 7345002;

export async function ensureUser(c: Tx, tenant: string, email: string): Promise<Role> {
  await c.query("SELECT pg_advisory_xact_lock($1)", [LOCK_KEY]);
  const known = await c.query("SELECT role FROM users WHERE email = $1", [email]);
  const admins = await c.query("SELECT count(*)::int AS n FROM users WHERE role = 'SUPER_ADMIN'");
  const verdict = decideAccess({
    known: known.rows.length > 0,
    adminCount: admins.rows[0].n,
    email,
    allowed: process.env.DASHBOARD_ADMIN_EMAIL,
  });
  if (verdict === "EXISTING") return known.rows[0].role as Role;
  if (verdict === "DENY") throw new AuthError(403, "not an authorised user");
  await c.query("INSERT INTO users (tenant_id, email, role) VALUES ($1, $2, 'SUPER_ADMIN')", [tenant, email]);
  await writeAudit(c, { email, tenant }, "ADMIN_LOCK_CLAIMED", null, {});
  return "SUPER_ADMIN";
}
