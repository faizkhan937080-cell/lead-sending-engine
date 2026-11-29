/** CSRF guard (DS2). One job: refuse a write that did not come from our own pages. */
import { AuthError } from "./cf-jwt";

export const COOKIE_OPTIONS = (secure: boolean) =>
  ({ httpOnly: true, sameSite: "strict", secure, path: "/" }) as const;

export function assertSameOrigin(h: Pick<Headers, "get">): void {
  const site = h.get("sec-fetch-site");
  if (site && site !== "same-origin" && site !== "none") throw new AuthError(403, "cross-site request");
  const origin = h.get("origin");
  if (!origin) return;
  const host = h.get("x-forwarded-host") || h.get("host");
  let originHost = "";
  try {
    originHost = new URL(origin).host;
  } catch {
    throw new AuthError(403, "bad origin");
  }
  if (!host || originHost !== host) throw new AuthError(403, "origin mismatch");
}
