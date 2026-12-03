/** /api/copilot/transcribe (PR #33). POST audio -> text with Groq whisper-large-v3-turbo (free). No key: 501, and the browser's own speech recognition takes over. */
import { NextResponse } from "next/server";
import { AuthError } from "@/lib/auth/cf-jwt";
import { currentActor } from "@/lib/auth/current";
import { scrub } from "@/lib/copilot/scrub";

export const dynamic = "force-dynamic";
export const maxDuration = 30;
const MAX_BYTES = 4 * 1024 * 1024;

export async function POST(req: Request) {
  try {
    await currentActor(true);
    const key = (process.env.GROQ_API_KEY ?? "").trim();
    if (!key) return NextResponse.json({ code: "NO_KEY" }, { status: 501 });
    const audio = (await req.formData()).get("audio");
    if (!(audio instanceof Blob) || !audio.size || audio.size > MAX_BYTES) return NextResponse.json({ code: "BAD_AUDIO" }, { status: 422 });
    const form = new FormData();
    form.append("file", audio, "speech.webm");
    form.append("model", "whisper-large-v3-turbo");
    form.append("response_format", "json");
    const res = await fetch("https://api.groq.com/openai/v1/audio/transcriptions", { method: "POST", headers: { Authorization: `Bearer ${key}` }, body: form, signal: AbortSignal.timeout(20_000) });
    if (!res.ok) return NextResponse.json({ code: "PROVIDER_ERROR" }, { status: 502 });
    return NextResponse.json({ text: scrub(String(((await res.json()) as any).text ?? "")).slice(0, 1000) });
  } catch (err) {
    const status = err instanceof AuthError ? err.status : 500;
    return NextResponse.json({ code: status === 500 ? "ERROR" : "DENIED" }, { status });
  }
}
