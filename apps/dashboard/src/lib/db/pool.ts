/** One small pool on the Neon -pooler URL (SD1, SD6). One job: hand out the connection pool. */
import { Pool } from "pg";

let pool: Pool | undefined;

export function getPool(): Pool {
  if (!pool) {
    pool = new Pool({
      connectionString: process.env.DATABASE_URL,
      max: 3,
      idleTimeoutMillis: 10_000,
      connectionTimeoutMillis: 10_000,
      statement_timeout: 15_000,
    });
  }
  return pool;
}

/** Tests only. */
export function setPool(next: Pool | undefined): void {
  pool = next;
}
