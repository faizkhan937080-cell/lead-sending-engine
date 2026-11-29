/** Environment switches. One job: read config in one place. Nothing here is logged. */
export const homeTenant = (): string => process.env.TENANT_ID || "agency_self";
export const isProduction = (): boolean => process.env.NODE_ENV === "production";

/** Local-only login bypass. Strictly off in production, whatever the flag says (DS2). */
export function devBypassEmail(): string | null {
  if (isProduction()) return null;
  if (process.env.DASHBOARD_DEV_BYPASS !== "true") return null;
  return (process.env.DASHBOARD_DEV_EMAIL || "dev@example.com").toLowerCase();
}

export const accessConfig = () => ({
  team: (process.env.CF_ACCESS_TEAM_DOMAIN || "").trim(),
  aud: (process.env.CF_ACCESS_AUD || "").trim(),
});

const TENANT_RE = /^[a-z0-9][a-z0-9_-]{0,62}$/;
export const isTenantId = (v: unknown): v is string => typeof v === "string" && TENANT_RE.test(v);
