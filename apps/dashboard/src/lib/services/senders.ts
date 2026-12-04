/** Sender fleet actions (SD3, SD4, DS3). One job: add a sender safely, lower its limit, pause or resume it. */
import { fernetEncrypt } from "../crypto/fernet";
import type { Tx } from "../db/tx";
import { clampDailyLimit, lowerOnly } from "../limits";
import { checkDomain, dnsPassed, type Dns } from "../mail/dns-check";
import { liveLogin, PROFILES } from "../mail/live-login";
import type { Outcome } from "./outcome";

export const POOLS = ["US", "IN", "UK"] as const;
export type NewSender = { email: string; provider: string; geoPool: string; displayName: string; password: string };
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function validateSender(s: NewSender): string | null {
  if (!EMAIL.test(s.email)) return "BAD_EMAIL";
  if (!(s.provider in PROFILES)) return "BAD_PROVIDER";
  if (!(POOLS as readonly string[]).includes(s.geoPool)) return "BAD_POOL";
  if (!s.password || s.password.length > 200) return "BAD_PASSWORD";
  return null;
}

/** Step 1 (no database): login + DNS. Nothing is encrypted or stored unless both pass (DS3). */
export async function preCheck(s: NewSender, dns?: Dns, probes?: Parameters<typeof liveLogin>[3]): Promise<string | null> {
  const bad = validateSender(s);
  if (bad) return bad;
  const login = await liveLogin(s.provider, s.email, s.password, probes);
  if (!login.ok) return login.code ?? "LOGIN_FAILED";
  if (s.provider === "gmail") return null; // a free Gmail address has no DNS of its own to check
  return dnsPassed(await checkDomain(s.email.split("@")[1], dns)) ? null : "DNS_FAILED";
}

/** Step 2: Fernet-encrypt and insert. The row starts in INCUBATION with limit 0; the engine ramps it. */
export async function insertSender(c: Tx, tenant: string, s: NewSender, key = process.env.FERNET_MASTER_KEY ?? ""): Promise<Outcome> {
  const token = fernetEncrypt(s.password, key);
  const row = await c.query(
    "INSERT INTO sender_accounts (tenant_id, email, display_name, provider, auth_type, sender_credentials_enc, geo_pool, status, daily_limit) " +
      "VALUES ($1, lower($2), $3, $4, 'APP_PASSWORD', $5, $6, 'INCUBATION', 0) ON CONFLICT (email) DO UPDATE SET " +
      // P0: a REMOVED or never-started (INCUBATION) mailbox is cleanly upserted (same row, history kept); a live one still says ALREADY_EXISTS.
      "display_name = EXCLUDED.display_name, provider = EXCLUDED.provider, sender_credentials_enc = EXCLUDED.sender_credentials_enc, geo_pool = EXCLUDED.geo_pool, " +
      "status = 'INCUBATION', daily_limit = 0, warmup_day = 0, paused_from = NULL, throttle_until_utc = NULL, updated_at = now() WHERE sender_accounts.status IN ('REMOVED', 'INCUBATION') RETURNING id",
    [tenant, s.email, s.displayName.slice(0, 80) || null, s.provider, token, s.geoPool],
  );
  return row.rowCount ? { code: "SENDER_ADDED", meta: { sender: row.rows[0].id } } : { code: "ALREADY_EXISTS" };
}

export async function setLimit(c: Tx, senderId: number, requested: unknown): Promise<Outcome> {
  const r = await c.query("SELECT provider, daily_limit FROM sender_accounts WHERE id = $1", [senderId]);
  if (!r.rows.length) return { code: "NOT_FOUND" };
  const verdict = lowerOnly(r.rows[0].provider, r.rows[0].daily_limit, requested);
  if (!verdict.ok) return { code: verdict.code };
  await c.query("UPDATE sender_accounts SET daily_limit = $2, updated_at = now() WHERE id = $1", [senderId, verdict.limit]);
  return { code: "LIMIT_SET", meta: { limit: verdict.limit, ceiling_applied: verdict.limit < Number(requested) } };
}

/** Only ACTIVE <-> STANDBY. Auth pauses and cooldowns belong to the engine. */
export async function pauseResume(c: Tx, senderId: number, pause: boolean): Promise<Outcome> {
  const [from, to] = pause ? ["ACTIVE", "STANDBY"] : ["STANDBY", "ACTIVE"];
  const r = await c.query("UPDATE sender_accounts SET status = $3, updated_at = now() WHERE id = $1 AND status = $2 RETURNING 1", [senderId, from, to]);
  return { code: r.rowCount ? (pause ? "PAUSED" : "RESUMED") : "NOT_ALLOWED" };
}

export { clampDailyLimit };
