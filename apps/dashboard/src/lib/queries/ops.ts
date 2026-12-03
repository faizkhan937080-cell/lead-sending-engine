/** Live operations feed (PR #26). One job: each workflow's last run (GitHub, public data) + the numeric event log (Neon). */
import { withTenant } from "../db/tx";
import { nextOf } from "../cron";
import { WORKFLOWS, eventText } from "../workflows";

export type Run = { file: string; label: string; last: string | null; status: string; next: string | null };

async function lastRun(file: string): Promise<{ at: string | null; status: string }> {
  const repo = process.env.GITHUB_REPO;
  if (!repo) return { at: null, status: "unknown" };
  try {
    const token = process.env.GITHUB_DISPATCH_TOKEN;
    const res = await fetch(`https://api.github.com/repos/${repo}/actions/workflows/${file}/runs?per_page=1`, {
      headers: { Accept: "application/vnd.github+json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      next: { revalidate: 60 },
    });
    if (!res.ok) return { at: null, status: "unknown" };
    const run = ((await res.json()) as any).workflow_runs?.[0];
    return run ? { at: run.updated_at ?? run.created_at, status: run.status === "completed" ? String(run.conclusion) : String(run.status) } : { at: null, status: "no runs yet" };
  } catch { return { at: null, status: "unknown" }; }
}

export async function loadOps(tenant: string, now = new Date()) {
  const runs: Run[] = await Promise.all(WORKFLOWS.map(async (w) => {
    const r = await lastRun(w.file);
    return { file: w.file, label: w.label, last: r.at, status: r.status, next: nextOf([...w.crons], now)?.toISOString() ?? null };
  }));
  const log = await withTenant(tenant, async (c) =>
    (await c.query("SELECT workflow, kind, n, sender_id, created_at_utc FROM ops_events ORDER BY id DESC LIMIT 15")).rows, true);
  return { runs, log: log.map((e) => ({ at: e.created_at_utc as string, workflow: e.workflow as string, text: eventText(e.kind, Number(e.n), e.sender_id === null ? null : Number(e.sender_id)) })) };
}
