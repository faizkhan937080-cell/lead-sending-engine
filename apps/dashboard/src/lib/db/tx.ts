/** Tenant transaction (A5, SD5). One job: every read/write runs inside BEGIN + the tenant id, then COMMIT. */
import type { PoolClient } from "pg";
import { isTenantId } from "../env";
import { getPool } from "./pool";

export type Tx = PoolClient;

/**
 * set_config(..., true) is SET LOCAL with a bind parameter: the tenant id lives for this transaction
 * only, so it is safe behind the PgBouncer transaction pooler. Row-Level Security does the rest.
 */
export async function withTenant<T>(tenant: string, fn: (c: Tx) => Promise<T>, readOnly = false): Promise<T> {
  if (!isTenantId(tenant)) throw new Error("invalid tenant id");
  const c = await getPool().connect();
  try {
    await c.query(readOnly ? "BEGIN READ ONLY" : "BEGIN");
    await c.query("SELECT set_config('app.current_tenant_id', $1, true)", [tenant]);
    const out = await fn(c);
    await c.query("COMMIT");
    return out;
  } catch (err) {
    await c.query("ROLLBACK").catch(() => undefined);
    throw err;
  } finally {
    c.release();
  }
}
