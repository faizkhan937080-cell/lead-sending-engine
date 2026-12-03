"use client";
/** Copilot voice (PR #33). One job: mic -> text (Groq Whisper through our route, else the browser's SpeechRecognition) and text -> speech (speechSynthesis). */
import { useCallback, useRef, useState } from "react";

type SR = { lang: string; interimResults: boolean; onresult: (e: any) => void; onerror: () => void; onend: () => void; start: () => void; stop: () => void };

export function useVoice(onText: (t: string) => void) {
  const [listening, setListening] = useState(false);
  const [speak, setSpeak] = useState(false);
  const rec = useRef<MediaRecorder | null>(null);
  const sr = useRef<SR | null>(null);

  const browserListen = useCallback((lang: string) => {
    const Ctor = (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition;
    if (!Ctor) return false;
    const r: SR = new Ctor();
    r.lang = lang; r.interimResults = false;
    r.onresult = (e) => onText(String(e.results?.[0]?.[0]?.transcript ?? ""));
    r.onerror = () => setListening(false); r.onend = () => setListening(false);
    sr.current = r; r.start(); setListening(true);
    return true;
  }, [onText]);

  const start = useCallback(async () => {
    const lang = navigator.language?.startsWith("hi") ? "hi-IN" : "en-IN";
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const probe = await fetch("/api/copilot", { cache: "no-store" }).then((r) => r.json()).catch(() => null);
      if (!probe?.status?.groq) { stream.getTracks().forEach((t) => t.stop()); if (!browserListen(lang)) setListening(false); return; }
      const chunks: Blob[] = [];
      const mr = new MediaRecorder(stream);
      mr.ondataavailable = (e) => chunks.push(e.data);
      mr.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop()); setListening(false);
        const form = new FormData(); form.append("audio", new Blob(chunks, { type: "audio/webm" }));
        const res = await fetch("/api/copilot/transcribe", { method: "POST", body: form }).catch(() => null);
        if (res?.ok) onText(String((await res.json()).text ?? "")); else browserListen(lang);
      };
      rec.current = mr; mr.start(); setListening(true);
      setTimeout(() => mr.state === "recording" && mr.stop(), 15_000);
    } catch { if (!browserListen(lang)) setListening(false); }
  }, [browserListen, onText]);

  const stop = useCallback(() => { if (rec.current?.state === "recording") rec.current.stop(); sr.current?.stop(); setListening(false); }, []);
  const say = useCallback((text: string) => {
    if (!speak || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text); u.lang = /[ऀ-ॿ]/.test(text) ? "hi-IN" : "en-IN";
    window.speechSynthesis.speak(u);
  }, [speak]);
  return { listening, start, stop, speak, setSpeak: (v: boolean) => { setSpeak(v); if (!v && "speechSynthesis" in window) window.speechSynthesis.cancel(); }, say };
}
