/** /api/copilot/tts (PR #36). POST {text, voice, speed}: scrubbed text -> neural MP3 (cacheable). 502 {fallback:true} tells the browser to use its own voice. GET: which voices exist. */
import { NextResponse } from "next/server";
import { AuthError } from "@/lib/auth/cf-jwt";
import { currentActor } from "@/lib/auth/current";
import { NEURAL_VOICES, synthesize } from "@/lib/copilot/edge-tts";
import { scrub } from "@/lib/copilot/scrub";
import { sanitizeForSpeech } from "@/lib/speech-text";

export const dynamic = "force-dynamic";
export const maxDuration = 20;
const none = (status: number, error: string) => NextResponse.json({ fallback: true, error }, { status, headers: { "Cache-Control": "no-store" } });

export async function GET() {
  try { await currentActor(); return NextResponse.json({ voices: Object.values(NEURAL_VOICES), limit: 1500 }, { headers: { "Cache-Control": "no-store" } }); }
  catch (err) { return none(err instanceof AuthError ? err.status : 500, "DENIED"); }
}

export async function POST(req: Request) {
  try {
    await currentActor(true);
    const body = (await req.json().catch(() => ({}))) as { text?: string; voice?: string; speed?: number };
    const text = scrub(sanitizeForSpeech(String(body.text ?? ""))).slice(0, 1500);      // PII shield first: nothing real is ever sent out
    const style = (body.voice && body.voice in NEURAL_VOICES ? body.voice : "neerja") as keyof typeof NEURAL_VOICES;
    const speed = [0.9, 1, 1.15].includes(Number(body.speed)) ? Number(body.speed) : 1;
    if (!text) return none(400, "EMPTY");
    const mp3 = await synthesize(text, style, speed);
    if (!mp3 || mp3.length < 200) return none(502, "NEURAL_UNAVAILABLE");
    return new NextResponse(new Uint8Array(mp3), { headers: { "Content-Type": "audio/mpeg", "Cache-Control": "private, max-age=3600" } });
  } catch (err) {
    return none(err instanceof AuthError ? err.status : 500, err instanceof AuthError ? "DENIED" : "ERROR");
  }
}
