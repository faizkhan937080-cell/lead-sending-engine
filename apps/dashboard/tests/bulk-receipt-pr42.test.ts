import { describe, expect, it, vi } from "vitest";
import { bulkAdd } from "../src/lib/services/bulk-mailboxes";
import { maskEmail, plainReason, stageOf, summary } from "../src/lib/services/bulk-receipt";

const actor = { email: "owner@example.com", role: "SUPER_ADMIN", tenant: "agency_self", home: "agency_self" } as never;
const PW = "abcdefghijklmnop";

describe("PR42 bulk-add per-row receipt", () => {
  it("every line gets a receipt with a stage, nothing is dropped, passwords never appear", async () => {
    const text = [`ok1@gmail.com | ${PW}`, `ok2@gmail.com | ${PW}`, `imap@gmail.com | ${PW}`, `smtp@gmail.com | ${PW}`,
      `short@gmail.com | abcdefghijklmnopqr`, `ok1@gmail.com | ${PW}`, "not-an-email | x"].join("\n");
    const add = vi.fn(async (_a: unknown, r: { email: string }) => ({ code: r.email.startsWith("imap") ? "IMAP_FAILED" : r.email.startsWith("smtp") ? "SMTP_FAILED" : "SENDER_ADDED" }));
    const audit = vi.fn(async () => undefined);
    const out = await bulkAdd(actor, text, { add, promote: async () => ({ code: "WARMUP_SET" }) } as never, audit);
    expect(out.map((r) => [r.receipt.line_number, r.receipt.status, r.receipt.stage])).toEqual([
      [1, "ADDED", "DB_SAVE"], [2, "ADDED", "DB_SAVE"], [3, "FAILED", "IMAP_AUTH"], [4, "FAILED", "SMTP_AUTH"],
      [5, "FAILED", "FORMAT"], [6, "FAILED", "DUPLICATE"], [7, "FAILED", "FORMAT"]]);
    expect(audit).toHaveBeenCalledTimes(1);
    expect((audit.mock.calls[0] as unknown[])[1]).toHaveLength(7);
    expect(JSON.stringify(out.map((r) => r.receipt))).not.toContain(PW);
    expect(out[4].receipt.reason_plain).toBe("Invalid 16-char App Password format (got 18 characters)");
    expect(summary(out.map((r) => r.receipt))).toMatch(/^2 Added, 5 Failed — Line 3: IMAP disabled in Gmail settings/);
  });
  it("masks addresses and maps codes to stages", () => {
    expect(maskEmail("dexter.itcodlab.com@gmail.com")).toBe("de***@gmail.com");
    expect(["DNS_FAILED", "ALREADY_EXISTS", "OVER_LIMIT", "ADDED_BUT_NOT_ALLOWED"].map(stageOf)).toEqual(["DNS_MX", "DUPLICATE", "FORMAT", "DB_SAVE"]);
    expect(plainReason("OVER_LIMIT")).toContain("25 lines");
  });
});
