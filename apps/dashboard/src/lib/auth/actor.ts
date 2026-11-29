/** Who is calling (DS2). One job: header -> verified email -> role + workspace. No page or action skips this. */
import { devBypassEmail, homeTenant, isTenantId } from "../env";
import { withTenant } from "../db/tx";
import { ensureUser, type Role } from "./admin-lock";
import { AuthError, verifyAccessJwt } from "./cf-jwt";
import { sessionEmail } from "./password-login";

export type Actor = { email: string; role: Role; tenant: string; home: string };
export const WORKSPACE_COOKIE = "lse_ws";

export async function actorFrom(h: Pick<Headers, "get">, workspace?: string): Promise<Actor> {
  const cf = h.get("cf-access-jwt-assertion");
  const email = devBypassEmail() ?? (cf ? await verifyAccessJwt(cf) : (await sessionEmail(h.get("cookie"))) ?? (await verifyAccessJwt(null)));
  const home = homeTenant();
  const role = await withTenant(home, (c) => ensureUser(c, home, email));
  let tenant = home;
  if (role === "SUPER_ADMIN" && workspace && workspace !== home) {
    if (!isTenantId(workspace)) throw new AuthError(403, "bad workspace");
    const known = await withTenant(workspace, (c) => c.query("SELECT 1 FROM organizations WHERE tenant_id = $1", [workspace]), true);
    if (known.rows.length) tenant = workspace;
  }
  return { email, role, tenant, home };
}
