/** GET /api/mcp (OS4). One job: read-only, auth-gated, zero-PII live KPIs for an AI agent. */
import { NextResponse } from "next/server";
import { AuthError } from "@/lib/auth/cf-jwt";
import { currentActor } from "@/lib/auth/current";
import { buildMcpPayload } from "@/lib/mcp-payload";
import { loadOverview } from "@/lib/queries/overview";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const actor = await currentActor();
    return NextResponse.json(buildMcpPayload(await loadOverview(actor.tenant)), { headers: { "Cache-Control": "no-store" } });
  } catch (err) {
    const status = err instanceof AuthError ? err.status : 500;
    return NextResponse.json({ error: status === 500 ? "ERROR" : "DENIED" }, { status });
  }
}
