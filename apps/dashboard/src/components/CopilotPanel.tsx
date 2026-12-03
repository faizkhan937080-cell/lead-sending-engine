"use client";
/** Copilot chat (PR #33, polished PR #36). One job: quick prompts, text and voice input, answers with thumbs up / down and optional speech. Read-only helper. */
import { useCallback, useEffect, useRef, useState } from "react";
import { rateCopilot } from "@/actions/copilot";
import { clearChat, loadChat, saveChat, type Turn } from "@/lib/copilot-store";
import { speakReply, speechSupported, stopAll, type Player } from "@/lib/speech-player";
import { loadPrefs, savePrefs, type VoicePrefs } from "@/lib/speech-voice";
import { Markdown } from "./Markdown";
import { ReplyBar } from "./ReplyBar";
import { useVoice } from "./useVoice";
import { VoiceSettings } from "./VoiceSettings";

const CHIPS = ["Abhi system ka status kya hai?", "Warm-up progress aur graduation kitna bacha hai?", "Koi mailbox spam ya pause mein hai?", "Aaj kya-kya hua aur kya pending hai?"];

export function CopilotPanel({ onClose }: { onClose: () => void }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [ai, setAi] = useState<boolean | null>(null);
  const [ready, setReady] = useState(false), [confirmClear, setConfirmClear] = useState(false);
  const [playing, setPlaying] = useState<number | null>(null), [paused, setPaused] = useState(false), [canSpeak, setCanSpeak] = useState(false);
  const [prefs, setPrefs] = useState<VoicePrefs>({ style: "neerja", speed: 1 });
  const player = useRef<Player | null>(null), prefsRef = useRef(prefs);
  prefsRef.current = prefs;
  const end = useRef<HTMLDivElement>(null), voiceOn = useRef(false);
  useEffect(() => { setTurns(loadChat()); setCanSpeak(speechSupported() || typeof Audio !== "undefined"); setPrefs(loadPrefs()); setReady(true); return () => stopAll(); }, []);
  useEffect(() => { if (ready) saveChat(turns); }, [turns, ready]);
  const halt = () => { stopAll(); player.current = null; setPlaying(null); setPaused(false); };
  const listen = async (i: number, text: string) => {
    if (playing === i && paused) { player.current?.resume(); setPaused(false); return; }
    halt(); setPlaying(i);
    const p = await speakReply(text, prefsRef.current, () => { setPlaying((c) => (c === i ? null : c)); setPaused(false); });
    if (p) player.current = p; else setPlaying(null);
  };
  const pause = () => { player.current?.pause(); setPaused(true); };
  const changePrefs = (p: VoicePrefs) => { setPrefs(p); savePrefs(p); };
  const clear = () => { halt(); clearChat(); setTurns([]); setConfirmClear(false); };
  const send = useCallback(async (text: string, history: Turn[]) => {
    const t = text.trim(); if (!t || busy) return;
    const next: Turn[] = [...history, { role: "user", content: t }];
    setTurns(next); setInput(""); setBusy(true);
    try {
      const res = await fetch("/api/copilot", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ messages: next.map(({ role, content }) => ({ role, content })) }) });
      const out = res.ok ? await res.json() : null;
      const reply = out?.reply || "Could not reach the assistant. Sign in again and retry.";
      setAi(out ? Boolean(out.ai) : null);
      setTurns([...next, { role: "assistant", content: reply, provider: out?.provider ?? "none" }]);
      if (voiceOn.current) void listen(next.length, reply);
    } finally { setBusy(false); }
  }, [busy]); // eslint-disable-line react-hooks/exhaustive-deps
  const voice = useVoice((t) => send(t, turns));
  voiceOn.current = voice.speak;
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [turns, busy]);
  const rate = async (i: number, v: number) => { setTurns((p) => p.map((t, j) => (j === i ? { ...t, rated: v } : t))); await rateCopilot(v, turns[i].provider ?? ""); };
  return (
    <aside className="glass-solid fixed inset-x-2 bottom-2 top-16 z-50 flex flex-col overflow-hidden sm:inset-x-auto sm:right-4 sm:w-[26rem]" aria-label="System AI">
      <header className="flex items-center justify-between gap-2 border-b border-line p-3">
        <div className="min-w-0"><h2 className="text-sm font-semibold">System AI</h2>
          <p className="text-xs text-mute">{ai === false ? "Built-in summary. Add GROQ_API_KEY (or GEMINI_API_KEY) to unlock full chat." : "Read-only. It cannot change anything or send mail."}</p></div>
        <div className="flex gap-1">
          {turns.length > 0 && (confirmClear
            ? <><button className="btn-ghost min-h-[36px] px-2 text-xs text-red" onClick={clear}>Delete chat?</button><button className="btn-ghost min-h-[36px] px-2 text-xs" onClick={() => setConfirmClear(false)}>Keep</button></>
            : <button className="btn-ghost min-h-[36px] px-2 text-xs" onClick={() => setConfirmClear(true)}>Clear Chat</button>)}
          <button className="btn-ghost min-h-[36px] px-2 text-xs" aria-pressed={voice.speak} onClick={() => { if (voice.speak) halt(); voice.setSpeak(!voice.speak); }}>{voice.speak ? "Voice on" : "Voice off"}</button>
          <VoiceSettings prefs={prefs} onChange={changePrefs} />
          <button className="btn-ghost min-h-[36px] px-3" onClick={onClose} aria-label="Close">✕</button></div>
      </header>
      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3 text-sm">
        {!turns.length && <div className="flex flex-wrap gap-1.5">{CHIPS.map((c) => <button key={c} className="btn-ghost min-h-[36px] px-3 text-left text-xs" onClick={() => send(c, [])}>{c}</button>)}</div>}
        {turns.map((t, i) => (
          <div key={i} className={t.role === "user" ? "ml-8 rounded-2xl rounded-br-md bg-gradient-to-br from-slate-700 to-indigo px-3 py-2 text-[14px] leading-[1.6] text-white shadow-sm" : "mr-3 rounded-2xl rounded-bl-md border border-line bg-card p-3 shadow-sm"}>
            {t.role === "user" ? <p className="whitespace-pre-wrap break-words">{t.content}</p> : <>
              <span className="mb-1 inline-block rounded-full bg-sub2 px-2 py-0.5 font-mono text-[10px] uppercase tracking-wide text-mute">{t.provider}</span>
              <Markdown text={t.content} />
              <ReplyBar text={t.content} canSpeak={canSpeak} state={playing === i ? (paused ? "paused" : "playing") : "idle"} rated={t.rated}
                onPlay={() => listen(i, t.content)} onPause={pause} onStop={halt} onRate={(v) => rate(i, v)} /></>}
          </div>
        ))}
        {busy && <p className="text-xs text-mute">Reading the live system</p>}
        <div ref={end} />
      </div>
      <form className="flex gap-2 border-t border-line p-2" onSubmit={(e) => { e.preventDefault(); send(input, turns); }}>
        <button type="button" className={`btn-ghost min-h-[40px] rounded-full px-3 ${voice.listening ? "bg-rose-50 text-red dark:bg-rose-500/15" : ""}`} aria-label={voice.listening ? "Stop microphone" : "Start microphone"} onClick={voice.listening ? voice.stop : voice.start}>{voice.listening ? "■" : "🎤"}</button>
        <input className="field min-w-0 flex-1 rounded-full px-4" value={input} maxLength={500} onChange={(e) => setInput(e.target.value)} placeholder="Ask about the system" aria-label="Question" />
        <button className="btn-primary min-h-[40px] rounded-full px-4" disabled={busy || !input.trim()}>Ask</button>
      </form>
    </aside>
  );
}
