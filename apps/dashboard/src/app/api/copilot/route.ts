/** /api/copilot (PR #33). POST {messages}: read-only, PII-free answer from Neon's live snapshot. GET: which free keys are set (booleans only). */
import { NextResponse } from "next/server";
import { AuthError } from "@/lib/auth/cf-jwt";
import { currentActor } from "@/lib/auth/current";
import { answer } from "@/lib/copilot/answer";
import { providerStatus } from "@/lib/copilot/providers";
import { loadSnapshot } from "@/lib/copilot/snapshot";

export const dynamic = "force-dynamic";
export const maxDuration = 60;
const fail = (err: unknown) => {
  const status = err instanceof AuthError ? err.status : 500;
  return NextResponse.json({ error: status === 500 ? "ERROR" : "DENIED" }, { status });
};

export async function GET() {
  try { await currentActor(); return NextResponse.json({ status: providerStatus() }, { headers: { "Cache-Control": "no-store" } }); } catch (err) { return fail(err); }
}

export async function POST(req: Request) {
  try {
    const actor = await currentActor(true);
    const body = await req.json().catch(() => ({}));
    return NextResponse.json(await answer(await loadSnapshot(actor.tenant), (body as any).messages), { headers: { "Cache-Control": "no-store" } });
  } catch (err) {
    return fail(err);
  }
}
