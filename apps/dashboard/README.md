# apps/dashboard: IT Code Lab sending dashboard (send.itcodlab.com)

Next.js (App Router) + Tailwind + `pg`. Six screens: Command Center, Replies, Mailboxes, Copy Brain,
Pipeline, Records. Apple-style white glass, Apple Blue and Precision Red.

## Run it
```
cd apps/dashboard
node scripts/bootstrap.mjs      # writes package.json + tsconfig.json (the repo gate refuses tracked *.json)
npm install
npm run typecheck && npm test && npm run build
```
Local dev: set `DASHBOARD_DEV_BYPASS=true` (never works in production) and run `npm run dev`.
Deploy: set the build command to `node scripts/bootstrap.mjs && npm install && npm run build`, root = `apps/dashboard`.

## Rules this app keeps
- The browser never talks to Neon. Every read and write runs on the server, in one transaction that starts
  with `set_config('app.current_tenant_id', ..., true)` (= SET LOCAL), so Row-Level Security applies.
- Every request is verified against Cloudflare Access (`Cf-Access-Jwt-Assertion`, signature, issuer, audience).
  First login claims SUPER_ADMIN (set `DASHBOARD_ADMIN_EMAIL`); strangers get 403 afterwards.
- Every action writes `admin_audit_log` (zero PII) in the same transaction as the change.
- No polling, no sockets: data loads on page open and on the Refresh button.
- Sender passwords are encrypted with Fernet after a live login + DNS check; `/api/senders` never returns them.
- The Kill-Switch can only turn sending OFF. Turning it on is the owner's decision, in Neon.
- Approve & Send, DNC sheet sync, Sync Now and Forget lead are queued in `dashboard_commands` and run by
  `python -m ops.dashboard_commands` (workflow `dashboard_commands.yml`, variable `ENABLE_DASHBOARD_COMMANDS`).
