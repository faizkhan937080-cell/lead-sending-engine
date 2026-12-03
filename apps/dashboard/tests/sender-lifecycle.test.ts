import { describe, expect, it } from "vitest";
import { queueSenderAction } from "../src/lib/services/sender-lifecycle";

describe("PR29 mailbox lifecycle", () => {
  it("refuses an unknown action before touching the database", async () => {
    expect((await queueSenderAction({ tenant: "agency_self", email: "o@example.com" } as never, 1, "DELETE_ALL")).code).toBe("BAD_ACTION");
  });
});
