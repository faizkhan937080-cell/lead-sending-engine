/** Command queue (DS2, SD2). One job: queue ONE worker command per action_uuid, and wake the worker. */
import type { Actor } from "../auth/actor";
import type { Tx } from "../db/tx";

export type CommandName = "APPROVE_SEND" | "REVERSE_DNC" | "SYNC_NOW" | "ERASE_LEAD" | "ADD_SUPPRESSION" | "SET_SENDER" | "SEND_REPLY";

export async function enqueue(
  c: Tx,
  actor: Actor,
  command: CommandName,
  actionUuid: string,
  payload: Record<string, unknown> = {},
): Promise<"QUEUED" | "ALREADY_QUEUED"> {
  const done = await c.query(
    "INSERT INTO dashboard_commands (tenant_id, command, action_uuid, payload_json, actor_email) " +
      "VALUES ($1, $2, $3, $4::jsonb, $5) ON CONFLICT (action_uuid) DO NOTHING RETURNING id",
    [actor.tenant, command, actionUuid, JSON.stringify(payload), actor.email],
  );
  return done.rowCount ? "QUEUED" : "ALREADY_QUEUED";
}

/** Best effort, after COMMIT: start the worker now. The 15-minute schedule is the safety net. */
export const wakeWorker = (env = process.env, doFetch: typeof fetch = fetch) => dispatchWorkflow("dashboard_commands.yml", env, doFetch);

/** PR #42: start one allow-listed workflow on main (Re-run Health Check uses risk_sentinel.yml). */
export async function dispatchWorkflow(file: "dashboard_commands.yml" | "risk_sentinel.yml", env = process.env, doFetch: typeof fetch = fetch): Promise<boolean> {
  const { GITHUB_DISPATCH_TOKEN: token, GITHUB_REPO: repo } = env;
  if (!token || !repo) return false;
  try {
    const url = `https://api.github.com/repos/${repo}/actions/workflows/${file}/dispatches`;
    const res = await doFetch(url, {
      method: "POST",
      headers: { authorization: `Bearer ${token}`, accept: "application/vnd.github+json" },
      body: JSON.stringify({ ref: env.GITHUB_REF || "main" }),
      signal: AbortSignal.timeout(5000),
    });
    return res.status === 204;
  } catch {
    return false;
  }
}
