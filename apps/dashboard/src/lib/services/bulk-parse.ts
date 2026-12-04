/** Bulk Add Mailboxes, step 1 (SD3, SD4). One job: turn pasted lines into checked rows. No network, no database. */
import { clampDailyLimit } from "../limits";
import { POOLS } from "./senders";

export const MAX_LINES = 25;
export const DEFAULT_POOL = "US";
export const DEFAULT_CAP = 5;
export type BulkRow = { n: number; email: string; password: string; displayName: string; geoPool: string; provider: string; cap: number; error?: string };

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function providerFor(email: string): string {
  return email.endsWith("@gmail.com") ? "gmail" : "google_workspace";
}

/** `email | app_password | display_name | region | daily_cap`; the last three may be blank. */
export function parseBulk(text: string): BulkRow[] {
  const lines = String(text ?? "").split(/\r?\n/).map((l) => l.trim()).filter(Boolean);   // PR #42: no line is ever dropped
  return lines.map((line, i) => {
    const [e = "", p = "", d = "", r = "", c = ""] = line.split("|").map((x) => x.trim());
    const email = e.toLowerCase();
    const password = p.replace(/\s+/g, "");
    const geoPool = (r || DEFAULT_POOL).toUpperCase();
    const asked = c === "" ? DEFAULT_CAP : Number(c);
    const row: BulkRow = { n: i + 1, email, password, displayName: d.slice(0, 80), geoPool, provider: providerFor(email), cap: 0 };
    if (i >= MAX_LINES) row.error = "OVER_LIMIT";
    else if (!EMAIL.test(email)) row.error = "BAD_EMAIL";
    else if (password.length !== 16) row.error = `BAD_PASSWORD_LENGTH_${password.length}`;
    else if (!(POOLS as readonly string[]).includes(geoPool)) row.error = "BAD_POOL";
    else if (!Number.isInteger(asked) || asked < 0) row.error = "BAD_CAP";
    else row.cap = clampDailyLimit(row.provider, asked);
    return row;
  });
}

export function duplicates(rows: BulkRow[]): BulkRow[] {
  const seen = new Set<string>();
  return rows.map((r) => {
    if (!r.error && seen.has(r.email)) return { ...r, error: "DUPLICATE_LINE" };
    seen.add(r.email);
    return r;
  });
}
