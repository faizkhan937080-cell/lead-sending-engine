/** /api/health/env (PR #42). GET: live environment health for the owner or the post-deploy smoke job (x-health-token). No secret values. */
import { NextResponse } from "next/server";
import { headers } from "next/headers";
import { currentActor } from "@/lib/auth/current";
import { healthEnv, tokenOk } from "@/lib/health-env";

export const dynamic = "force-dynamic";

export async function GET() {
  const h = await headers();
  if (!tokenOk(h.get("x-health-token"))) {
    try { await currentActor(); } catch { return NextResponse.json({ error: "DENIED" }, { status: 401, headers: { "Cache-Control": "no-store" } }); }
  }
  return NextResponse.json(await healthEnv(), { headers: { "Cache-Control": "no-store" } });
}
