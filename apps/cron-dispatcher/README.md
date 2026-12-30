# Cron dispatcher (free Cloudflare Worker)

GitHub's own `schedule:` cron is best-effort and often skips hours. This Worker starts the workflows on time,
always on `ref: main`, so the newest merged code runs and no old run can loop.

| Cron (UTC) | Workflows |
|---|---|
| `*/30 * * * *` | `recovery_warmup.yml`, `rollup_mirror.yml`, `imap_watcher.yml` (one shared database wake every 30 min: Neon free = 100 CU-h/month) |
| `30 15 * * *` (21:00 IST) | `health_digest.yml` (dead-man's switch) |

The workflows keep their own `schedule:` as a passive backup. A Postgres advisory lock plus each workflow's
`concurrency` group stop a Worker run and a backup run from overlapping.

## Deploy (one time, free)
1. GitHub: Settings → Developer settings → Fine-grained tokens → new token, only this repo, permission **Actions: Read and write**.
2. In this folder: `npx wrangler login`, then `npx wrangler secret put GITHUB_TOKEN` (paste the token), then `npx wrangler deploy`.
3. Cloudflare dashboard → Workers → `itcodlab-cron-dispatcher` → Triggers shows the three crons.

Cost: Cloudflare Workers free plan (cron triggers included). No data is stored; logs show only the workflow name and HTTP status.
