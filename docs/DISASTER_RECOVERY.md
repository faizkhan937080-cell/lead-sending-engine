# Disaster recovery

Everything runs in the cloud (GitHub Actions, Neon, Vercel, Google Drive). Nothing is saved on a personal computer.

## What is backed up, and when
- Workflow `backup.yml`, cron `0 2 */2 * *` (about every 2 days, 02:00 UTC) and manual Run workflow. Needs variable `ENABLE_BACKUP=true`.
- One encrypted file (Fernet, `FERNET_MASTER_KEY`) into the Drive folder `Lead Sending Backups`, rotating over the 4 owner-made slot files `lse-backup-slot-1` to `lse-backup-slot-4` (the oldest slot is overwritten; no new files, so no Drive 403).
- Contents: sender_accounts (passwords stay Fernet-encrypted), leads, outreach_messages, approval_queue, suppression_list, system_config, admin_audit_log, copy_brain_stats, company_locks, dashboard_daily_rollups, warmup_reply_queue, seed_placement_logs, ops_events, dashboard_commands, sync_checkpoints; the latest STATE.md snapshot (first line); a manifest (row counts, SHA-256, schema version).
- Every run is logged in Neon table `backup_runs` (time, slot, size, SHA-256, verified flag). The home page card "Backup status" shows it.
- Alerts: a failed backup sends an urgent ntfy push; a good one sends a quiet one.

## Check a backup (dry-run, writes nothing)
Each backup is verified right after the upload (decrypt + checksum). To re-check by hand run `python -m ops.restore_verify` (needs `BACKUPS_FOLDER_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON`, `FERNET_MASTER_KEY`). The monthly job also runs `python -m db.restore_test`.

## Restore steps
1. Create a new Neon database; set `DATABASE_URL` in GitHub Actions Secrets and Vercel.
2. Run workflow `migrate` (applies every migration, builds empty tables).
3. Download the newest slot file from Drive, decrypt it with the same `FERNET_MASTER_KEY`, then gunzip. Each line is `{"t": table, "r": row}`; the first line is the STATE.md snapshot, the last is the manifest.
4. Load the rows table by table with `INSERT ... ON CONFLICT DO NOTHING` (the tenant id is inside each row). Passwords load as they are (still encrypted) and work with the same `FERNET_MASTER_KEY`.
5. Keep `GLOBAL_SEND_ENABLED=false` and DRY_RUN on until the Command Center shows all checks green.
6. Never lose `FERNET_MASTER_KEY`: without it the backup and the mailbox passwords cannot be opened.
