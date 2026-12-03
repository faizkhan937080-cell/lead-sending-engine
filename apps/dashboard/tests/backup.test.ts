import { describe, expect, it } from "vitest";
import { nextBackupIn } from "../src/lib/queries/backup";

describe("PR28 backup countdown", () => {
  const now = new Date("2026-12-04T12:00:00Z");
  it("counts 48 hours from the last good backup", () => {
    expect(nextBackupIn("2026-12-04T02:00:00Z", now)).toEqual({ due: false, hours: 38, minutes: 0 });
  });
  it("is due when old or never run", () => {
    expect(nextBackupIn("2026-12-01T00:00:00Z", now).due).toBe(true);
    expect(nextBackupIn(null, now).due).toBe(true);
  });
});
