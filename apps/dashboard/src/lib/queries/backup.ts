/** Backup status (PR #28). One job: the last backup runs and when the next one is due (every 48 hours). */
import { withTenant } from "../db/tx";

export const BACKUP_EVERY_MS = 48 * 3600_000;

export type BackupRun = { id: number; created_at_utc: string; status: string; slot_used: string | null; size_bytes: number; sha256_checksum: string | null; verified: boolean; schema_version: string | null };

export function nextBackupIn(lastOk: string | Date | null, now = new Date()): { due: boolean; hours: number; minutes: number } {
  const left = lastOk ? new Date(lastOk).getTime() + BACKUP_EVERY_MS - now.getTime() : 0;
  const m = Math.max(0, Math.floor(left / 60_000));
  return { due: left <= 0, hours: Math.floor(m / 60), minutes: m % 60 };
}

export async function loadBackups(tenant: string): Promise<BackupRun[]> {
  try {
    return await withTenant(tenant, async (c) => (await c.query(
      "SELECT id, created_at_utc, status, slot_used, size_bytes::float8 AS size_bytes, sha256_checksum, verified, schema_version FROM backup_runs ORDER BY id DESC LIMIT 8")).rows, true);
  } catch {
    return [];
  }
}
