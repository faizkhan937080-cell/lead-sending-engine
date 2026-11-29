/** Test kit: a throwaway schema with every migration, queried as a NON-superuser so Row-Level Security really applies. */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { randomUUID } from "node:crypto";
import { Pool } from "pg";
import { setPool } from "../src/lib/db/pool";

export const URL_ = process.env.TEST_DATABASE_URL;
const ROLE = "lse_dash_test";
const MIGRATIONS = join(__dirname, "..", "..", "..", "db", "migrations");

export async function createWorld() {
  const schema = "dash_" + randomUUID().replace(/-/g, "").slice(0, 10);
  const admin = new Pool({ connectionString: URL_, max: 1 });
  await admin.query(`DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '${ROLE}') THEN CREATE ROLE ${ROLE} NOSUPERUSER NOBYPASSRLS; END IF; END $$`);
  await admin.query(`CREATE SCHEMA ${schema}`);
  const c = await admin.connect();
  await c.query(`SET search_path TO ${schema}`);
  for (const f of readdirSync(MIGRATIONS).filter((n) => n.endsWith(".sql")).sort()) await c.query(readFileSync(join(MIGRATIONS, f), "utf8"));
  await c.query(`GRANT USAGE ON SCHEMA ${schema} TO ${ROLE}`);
  await c.query(`GRANT ALL ON ALL TABLES IN SCHEMA ${schema} TO ${ROLE}`);
  await c.query(`GRANT ALL ON ALL SEQUENCES IN SCHEMA ${schema} TO ${ROLE}`);
  c.release();
  const app = new Pool({ connectionString: URL_, max: 2, options: `-c search_path=${schema}` });
  app.on("connect", (client) => { client.query(`SET ROLE ${ROLE}`); });
  setPool(app);
  return {
    schema, app,
    async seed(sql: string, params: unknown[] = []) {
      const s = await admin.connect();
      try { await s.query(`SET search_path TO ${schema}`); return await s.query(sql, params); } finally { s.release(); }
    },
    async drop() { setPool(undefined); await app.end(); await admin.query(`DROP SCHEMA ${schema} CASCADE`); await admin.end(); },
  };
}

export const actor = (email = "owner@example.com", tenant = "agency_self") => ({ email, role: "SUPER_ADMIN" as const, tenant, home: tenant });
