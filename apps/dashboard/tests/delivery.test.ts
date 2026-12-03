import { describe, expect, it } from "vitest";
import { deliveryView } from "../src/lib/delivery";

const row = (status: string, result: string | null = null) => ({ status, result, created_at_utc: "2026-12-04T10:00:00Z", finished_at_utc: "2026-12-04T10:02:00Z" });

describe("PR30 delivery state", () => {
  it("walks Queued, Sending, Sent", () => {
    expect(deliveryView(row("PENDING"))?.label).toBe("Queued");
    expect(deliveryView(row("RUNNING"))?.label).toBe("Sending");
    expect(deliveryView(row("DONE", "SENT"))).toMatchObject({ label: "Sent", retry: false, at: "2026-12-04T10:02:00Z" });
  });
  it("shows Failed with a retry and a reason, and nothing before any reply", () => {
    expect(deliveryView(row("DONE", "NOT_SENT"))).toMatchObject({ label: "Failed", retry: true });
    expect(deliveryView(row("FAILED"))?.retry).toBe(true);
    expect(deliveryView(null)).toBeNull();
  });
});
