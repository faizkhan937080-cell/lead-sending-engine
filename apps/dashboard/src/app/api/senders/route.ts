/** /api/senders (SD4, DS3). GET: masked list, never the credential column. POST: write-only add (checked, then Fernet). */
import { NextResponse } from "next/server";
import { AuthError } from "@/lib/auth/cf-jwt";
import { currentActor } from "@/lib/auth/current";
import { loadFleet } from "@/lib/queries/fleet";
import { addSenderFlow } from "@/lib/services/add-sender-flow";

export const dynamic = "force-dynamic";
const fail = (err: unknown) => {
  const status = err instanceof AuthError ? err.status : 500;
  return NextResponse.json({ error: status === 500 ? "ERROR" : "DENIED" }, { status });
};

export async function GET() {
  try {
    const actor = await currentActor();
    const rows = await loadFleet(actor.tenant);
    return NextResponse.json({ senders: rows.map(({ trend, ...r }) => r) }, { headers: { "Cache-Control": "no-store" } });
  } catch (err) {
    return fail(err);
  }
}

export async function POST(req: Request) {
  try {
    const actor = await currentActor(true);
    const b = await req.json();
    const out = await addSenderFlow(actor, {
      email: String(b.email ?? ""), provider: String(b.provider ?? ""), geoPool: String(b.geoPool ?? ""),
      displayName: String(b.displayName ?? ""), password: String(b.password ?? ""),
    });
    return NextResponse.json({ code: out.code }, { status: out.code === "SENDER_ADDED" ? 201 : 422 });
  } catch (err) {
    return fail(err);
  }
}
