/**
 * SD3 ceilings. MUST equal safety/safety_guard.py (a Python test compares them), and the
 * database re-checks nothing: this clamp is the dashboard's only gate. It can only LOWER a limit.
 */
export const FREE_GMAIL_MAX_COLD_PER_DAY = 15;
export const CUSTOM_DOMAIN_MAX_COLD_PER_DAY = 50;
const FREE = new Set(["gmail", "free_gmail", "gmail_free"]);
const CUSTOM = new Set(["google_workspace", "custom_domain", "microsoft365", "zoho", "custom"]);

export const ceilingFor = (provider: string): number =>
  CUSTOM.has(provider.trim().toLowerCase()) ? CUSTOM_DOMAIN_MAX_COLD_PER_DAY : FREE_GMAIL_MAX_COLD_PER_DAY;

const count = (v: unknown): number => {
  const n = Math.trunc(Number(v));
  return Number.isFinite(n) && n > 0 ? n : 0;
};

export const clampDailyLimit = (provider: string, requested: unknown): number =>
  Math.min(count(requested), ceilingFor(provider));

export type LimitVerdict = { ok: true; limit: number } | { ok: false; code: "LIMIT_CAN_ONLY_LOWER" };

/** The owner may lower today's limit, never raise it. */
export function lowerOnly(provider: string, current: number, requested: unknown): LimitVerdict {
  const limit = clampDailyLimit(provider, requested);
  return limit > Math.min(current, ceilingFor(provider)) ? { ok: false, code: "LIMIT_CAN_ONLY_LOWER" } : { ok: true, limit };
}

export const isFree = (provider: string): boolean => FREE.has(provider.trim().toLowerCase());
