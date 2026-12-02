/** Suppression input rules (PR #14). One job: clean and check ONE value; the worker re-checks every rule. */
import { FREEMAIL_DOMAINS } from "./generated/freemail";

export type SuppressionScope = "DOMAIN" | "EMAIL";
export type Checked = { ok: true; scope: SuppressionScope; value: string } | { ok: false; code: "BAD_VALUE" | "BAD_SCOPE" | "REJECTED_FREEMAIL" };

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const DOMAIN = /^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/;

/** Exact match or a subdomain of a listed free-mail domain (same rule as safety/freemail.py). */
export function isFreeMail(domain: string, list: readonly string[] = FREEMAIL_DOMAINS): boolean {
  const d = domain.trim().toLowerCase().replace(/^\.+|\.+$/g, "");
  return Boolean(d) && list.some((f) => d === f || d.endsWith("." + f));
}

export function checkSuppression(scope: string, raw: string): Checked {
  const value = raw.trim().toLowerCase();
  if (scope === "EMAIL") return EMAIL.test(value) ? { ok: true, scope, value } : { ok: false, code: "BAD_VALUE" };
  if (scope !== "DOMAIN") return { ok: false, code: "BAD_SCOPE" };
  const domain = value.replace(/^@/, "");
  if (domain.includes("@") || !DOMAIN.test(domain)) return { ok: false, code: "BAD_VALUE" };
  return isFreeMail(domain) ? { ok: false, code: "REJECTED_FREEMAIL" } : { ok: true, scope, value: domain };
}
