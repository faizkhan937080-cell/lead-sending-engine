/** Next.js glue (DS2). One job: the actor of the request being served, or a 401/403 error. */
import { cookies, headers } from "next/headers";
import { actorFrom, WORKSPACE_COOKIE, type Actor } from "./actor";
import { assertSameOrigin } from "./csrf";
import { AuthError } from "./cf-jwt";
import type { Outcome } from "../services/outcome";

export async function currentActor(write = false): Promise<Actor> {
  const h = await headers();
  if (write) assertSameOrigin(h);
  return actorFrom(h, (await cookies()).get(WORKSPACE_COOKIE)?.value);
}

/** Wrap a server action: errors become codes, never stack traces or messages with data. */
export async function guarded(fn: (actor: Actor) => Promise<Outcome>): Promise<Outcome> {
  try {
    return await fn(await currentActor(true));
  } catch (err) {
    if (err instanceof AuthError) return { code: err.status === 401 ? "UNAUTHENTICATED" : "FORBIDDEN" };
    return { code: "ERROR" };
  }
}
