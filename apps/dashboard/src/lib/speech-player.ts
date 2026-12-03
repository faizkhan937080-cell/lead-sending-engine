/** Speech player (PR #36). One job: play one reply with free neural voice when the server can make it, else the best browser voice. Play, pause, stop. */
import { chunkSentences, hasDevanagari, sanitizeForSpeech } from "./speech-text";
import { pickVoice, STYLES, type VoicePrefs } from "./speech-voice";

export type Player = { pause: () => void; resume: () => void; stop: () => void };
export const speechSupported = () => typeof window !== "undefined" && "speechSynthesis" in window;
const OFF = "lse_tts_off";
let current: Player | null = null;

export function stopAll(): void { current?.stop(); current = null; if (speechSupported()) window.speechSynthesis.cancel(); }

async function neural(text: string, prefs: VoicePrefs, hindi: boolean): Promise<string | null> {
  if (sessionStorage.getItem(OFF)) return null;
  try {
    const res = await fetch("/api/copilot/tts", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, voice: hindi ? "swara" : prefs.style, speed: prefs.speed }), signal: AbortSignal.timeout(12_000) });
    if (!res.ok || !(res.headers.get("content-type") ?? "").includes("audio")) { sessionStorage.setItem(OFF, "1"); return null; }
    return URL.createObjectURL(await res.blob());
  } catch { sessionStorage.setItem(OFF, "1"); return null; }
}

function browserSpeak(text: string, prefs: VoicePrefs, hindi: boolean, done: () => void): Player {
  const synth = window.speechSynthesis, chunks = chunkSentences(text); let i = 0, dead = false;
  const voice = pickVoice(synth.getVoices(), prefs.style, hindi);
  const next = () => {
    if (dead || i >= chunks.length) { if (!dead) done(); return; }
    const u = new SpeechSynthesisUtterance(chunks[i++]);
    u.lang = voice?.lang ?? (hindi ? "hi-IN" : STYLES[prefs.style].lang);
    u.voice = synth.getVoices().find((v) => v.name === voice?.name) ?? null;
    u.rate = Math.min(1.02, Math.max(0.9, prefs.speed === 1 ? 1 : prefs.speed)); u.pitch = 1;
    u.onend = next; u.onerror = () => { if (!dead) done(); };
    synth.speak(u);
  };
  synth.cancel(); next();
  return { pause: () => synth.pause(), resume: () => synth.resume(), stop: () => { dead = true; synth.cancel(); } };
}

/** Starts playing; onEnd fires when it finishes or is stopped. Returns a controller (or null when nothing can speak). */
export async function speakReply(raw: string, prefs: VoicePrefs, onEnd: () => void): Promise<Player | null> {
  stopAll();
  const text = sanitizeForSpeech(raw).slice(0, 1500); if (!text) return null;
  const hindi = hasDevanagari(raw);
  const url = await neural(text, prefs, hindi);
  if (url) {
    const a = new Audio(url); a.playbackRate = prefs.speed;
    const end = () => { URL.revokeObjectURL(url); onEnd(); };
    a.onended = end; a.onerror = end;
    current = { pause: () => a.pause(), resume: () => void a.play(), stop: () => { a.onended = null; a.pause(); URL.revokeObjectURL(url); } };
    await a.play().catch(end);
    return current;
  }
  if (!speechSupported()) return null;
  current = browserSpeak(text, prefs, hindi, onEnd);
  return current;
}
