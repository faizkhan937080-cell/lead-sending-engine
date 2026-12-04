import { describe, expect, it, vi } from "vitest";
import { ntfyTarget, pushNtfy } from "../src/lib/ntfy";
import { slaState } from "../src/lib/sla";
import { VIEWS } from "../src/lib/queries/inbox";
import { sendReply } from "../src/lib/services/inbox";

const actor = { tenant: "agency_self", email: "owner@example.com" } as never;
const tx = (rows: Record<string, unknown[]>) => ({
  query: vi.fn(async (sql: string) => {
    const hit = Object.keys(rows).find((k) => sql.includes(k));
    return { rows: hit ? rows[hit] : [], rowCount: hit ? 1 : 0 };
  }),
}) as never;

describe("PR27 inbox", () => {
  it("has the seven triage tabs", () => expect(Object.values(VIEWS)).toEqual(["Interested", "Needs Review", "Referral", "OOO", "Not Interested", "DNC", "Automated / Bots"]));
  it("SLA states", () => {
    expect(slaState("PENDING", null, 10)).toBe("WAITING");
    expect(slaState("PENDING", null, 31)).toBe("BREACHED");
    expect(slaState("REPLIED_BY_HUMAN", null, 99)).toBe("REPLIED");
    expect(slaState("PENDING", "HUMAN_HANDOFF", 99)).toBe("LOCKED");
  });
  it("ntfy target prefers the URL, else the 24-char topic, else none", () => {
    expect(ntfyTarget({ NTFY_TOPIC_URL: "https://ntfy.sh/abc_def" })).toBe("https://ntfy.sh/abc_def");
    expect(ntfyTarget({ NTFY_TOPIC: "a".repeat(24) })).toBe(`https://ntfy.sh/${"a".repeat(24)}`);
    expect(ntfyTarget({ NTFY_TOPIC_URL: "http://bad" })).toBeNull();
    expect(ntfyTarget({})).toBeNull();
  });
  it("ntfy push skips when unset and never throws", async () => {
    expect(await pushNtfy("t", "m", {} as never)).toBe(false);
    const boom = vi.fn().mockRejectedValue(new Error("x"));
    expect(await pushNtfy("t", "m", { NTFY_TOPIC_URL: "https://ntfy.sh/abc" } as never, boom)).toBe(false);
  });
  it("send reply validates then queues once", async () => {
    expect((await sendReply(tx({}), actor, 1, { body: "  " })).code).toBe("EMPTY_BODY");
    expect((await sendReply(tx({}), actor, 1, { body: "x".repeat(2001) })).code).toBe("TOO_LONG");
    expect((await sendReply(tx({}), actor, 1, { body: "hi" })).code).toBe("NOT_FOUND");
    const off = tx({ "FROM approval_queue": [{}], GLOBAL_SEND_ENABLED: [{ value: "false" }] });
    expect((await sendReply(off, actor, 1, { body: "hi" })).code).toBe("SENDING_DISABLED");
    const on = tx({ "FROM approval_queue": [{}], GLOBAL_SEND_ENABLED: [{ value: "true" }], "INSERT INTO dashboard_commands": [{ id: 1 }] });
    expect((await sendReply(on, actor, 1, { body: "hi" })).code).toBe("QUEUED");
    expect((await sendReply(on, actor, 1, { body: "hi", cc: "not-mail" })).code).toBe("BAD_ADDRESS");
  });
});
