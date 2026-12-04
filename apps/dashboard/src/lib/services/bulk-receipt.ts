/** Bulk Add receipt (PR #42). One job: turn a row's result code into a stage + plain reason + masked address. Never a password. */
export type Stage = "FORMAT" | "DUPLICATE" | "DNS_MX" | "IMAP_AUTH" | "SMTP_AUTH" | "DB_SAVE";
export type Receipt = { line_number: number; masked_email: string; status: "ADDED" | "FAILED"; stage: Stage; reason_plain: string };

export function maskEmail(email: string): string {
  const [local = "", domain = ""] = String(email ?? "").split("@");
  if (!domain) return local ? `${local.slice(0, 2)}***` : "-";
  return `${local.slice(0, 2)}***@${domain}`;
}

export function stageOf(code: string): Stage {
  if (/^(BAD_|OVER_LIMIT|UNSUPPORTED)/.test(code)) return "FORMAT";
  if (/DUPLICATE|ALREADY_EXISTS/.test(code)) return "DUPLICATE";
  if (/DNS/.test(code)) return "DNS_MX";
  if (/IMAP/.test(code)) return "IMAP_AUTH";
  if (/SMTP|LOGIN/.test(code)) return "SMTP_AUTH";
  return "DB_SAVE";
}

export function plainReason(code: string): string {
  const len = /^BAD_PASSWORD_LENGTH_(\d+)$/.exec(code);
  if (len) return `Invalid 16-char App Password format (got ${len[1]} characters)`;
  const map: Record<string, string> = {
    BAD_EMAIL: "Not a valid email address", BAD_POOL: "Region must be one of the allowed pools", BAD_CAP: "Daily cap must be a whole number",
    OVER_LIMIT: "Only 25 lines per submit: add this line again", DUPLICATE_LINE: "Same mailbox appears twice in this paste",
    ALREADY_EXISTS: "This mailbox is already added", DNS_FAILED: "Domain DNS check (MX / SPF) failed", UNSUPPORTED: "This mail provider is not supported",
    IMAP_FAILED: "IMAP disabled in Gmail settings or wrong App Password", SMTP_FAILED: "SMTP login failed: check the App Password",
  };
  return map[code] ?? (code.startsWith("ADDED_BUT_") ? "Saved but could not move to WARMUP: open Actions" : "Could not save: try this line again");
}

export const receipt = (n: number, email: string, ok: boolean, code: string): Receipt =>
  ({ line_number: n, masked_email: maskEmail(email), status: ok ? "ADDED" : "FAILED", stage: ok ? "DB_SAVE" : stageOf(code), reason_plain: ok ? code : plainReason(code) });

export function summary(rows: Receipt[]): string {
  const added = rows.filter((r) => r.status === "ADDED").length, failed = rows.filter((r) => r.status === "FAILED");
  const head = `${added} Added, ${failed.length} Failed`;
  return failed.length ? `${head} — ${failed.map((r) => `Line ${r.line_number}: ${r.reason_plain}`).join("; ")}` : head;
}
