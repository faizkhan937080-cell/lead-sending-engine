/** Neural voice (PR #36). One job: ask the free Edge read-aloud service for an MP3 of already-scrubbed text. Any failure returns null so the browser voice takes over. */
import { createHash, randomUUID } from "node:crypto";

export const NEURAL_VOICES = { neerja: "en-IN-NeerjaNeural", swara: "hi-IN-SwaraNeural", aria: "en-US-AriaNeural" } as const;
const TOKEN = "6A5AA1D4EAFF4E9FB37E23D68491D6F4";
const BASE = "wss://speech.platform.bing.com/consumer/speech/synthesize/readaloud/edge/v1";
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0";
const MAX_CHARS = 1500, TIMEOUT_MS = 9000;

const gec = (): string => {
  const ticks = Math.floor((Date.now() / 1000 + 11644473600) / 300) * 300 * 1e7;
  return createHash("sha256").update(`${ticks}${TOKEN}`, "ascii").digest("hex").toUpperCase();
};
const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const stamp = () => new Date().toUTCString();

export function buildSsml(text: string, voice: string, speed: number): string {
  const lang = voice.slice(0, 5);
  const rate = `${speed >= 1 ? "+" : "-"}${Math.abs(Math.round((speed - 1) * 100))}%`;
  return `<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='${lang}'><voice name='${voice}'><prosody pitch='+0Hz' rate='${rate}' volume='+0%'>${esc(text)}</prosody></voice></speak>`;
}

export async function synthesize(text: string, style: keyof typeof NEURAL_VOICES, speed: number): Promise<Buffer | null> {
  const clean = String(text ?? "").slice(0, MAX_CHARS);
  const Ctor = (globalThis as any).WebSocket;
  if (!clean.trim() || !Ctor) return null;
  const voice = NEURAL_VOICES[style] ?? NEURAL_VOICES.neerja;
  const url = `${BASE}?TrustedClientToken=${TOKEN}&Sec-MS-GEC=${gec()}&Sec-MS-GEC-Version=1-130.0.2849.68&ConnectionId=${randomUUID().replace(/-/g, "")}`;
  return new Promise<Buffer | null>((resolve) => {
    const parts: Buffer[] = [];
    let ws: any, settled = false;
    const finish = (out: Buffer | null) => { if (settled) return; settled = true; clearTimeout(timer); try { ws?.close(); } catch { /* ignore */ } resolve(out); };
    const timer = setTimeout(() => finish(null), TIMEOUT_MS);
    try {
      ws = new Ctor(url, { headers: { Origin: "chrome-extension://jdiccldimpdaibmpdkjnbmckianbfold", "User-Agent": UA } });
    } catch { return finish(null); }
    ws.binaryType = "arraybuffer";
    ws.onerror = () => finish(null);
    ws.onclose = () => finish(parts.length ? Buffer.concat(parts) : null);
    ws.onopen = () => {
      const id = randomUUID().replace(/-/g, "");
      ws.send(`X-Timestamp:${stamp()}\r\nContent-Type:application/json; charset=utf-8\r\nPath:speech.config\r\n\r\n{"context":{"synthesis":{"audio":{"metadataoptions":{"sentenceBoundaryEnabled":"false","wordBoundaryEnabled":"false"},"outputFormat":"audio-24khz-48kbitrate-mono-mp3"}}}}`);
      ws.send(`X-RequestId:${id}\r\nContent-Type:application/ssml+xml\r\nX-Timestamp:${stamp()}Z\r\nPath:ssml\r\n\r\n${buildSsml(clean, voice, speed)}`);
    };
    ws.onmessage = (ev: { data: unknown }) => {
      if (typeof ev.data === "string") { if (ev.data.includes("Path:turn.end")) finish(parts.length ? Buffer.concat(parts) : null); return; }
      const buf = Buffer.from(ev.data as ArrayBuffer);
      const head = buf.readUInt16BE(0);
      if (buf.subarray(2, 2 + head).toString().includes("Path:audio")) parts.push(buf.subarray(2 + head));
    };
  });
}
