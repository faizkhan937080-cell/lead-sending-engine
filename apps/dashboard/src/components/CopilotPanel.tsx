"use client";
/** Copilot chat (PR #33). One job: quick prompts, text and voice input, answers with thumbs up / down and optional speech. Read-only helper. */
import { useCallback, useEffect, useRef, useState } from "react";
import { rateCopilot } from "@/actions/copilot";
import { clearChat, loadChat, saveChat, type Turn } from "@/lib/copilot-store";
import { play, speechSupported, stop as stopSpeech } from "@/lib/speech";
import { useVoice } from "./useVoice";

const CHIPS = ["Abhi system ka status kya hai?", "Warm-up progress aur graduation kitna bacha hai?", "Koi mailbox spam ya pause mein hai?", "Aaj kya-kya hua aur kya pending hai?"];

export function CopilotPanel({ onClose }: { onClose: () => void }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [ai, setAi] = useState<boolean | null>(null);
  const [ready, setReady] = useState(false), [confirmClear, setConfirmClear] = useState(false);
  const [playing, setPlaying] = useState<number | null>(null), [canSpeak, setCanSpeak] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { setTurns(loadChat()); setCanSpeak(speechSupported()); setReady(true); return () => stopSpeech(); }, []);
  useEffect(() => { if (ready) saveChat(turns); }, [turns, ready]);
  const listen = (i: number) => { if (playing === i) { stopSpeech(); setPlaying(null); return; } setPlaying(i); if (!play(turns[i].content, () => setPlaying((p) => (p === i ? null : p)))) setPlaying(null); };
  const clear = () => { stopSpeech(); setPlaying(null); clearChat(); setTurns([]); setConfirmClear(false); };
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
      voice.say(reply);
    } finally { setBusy(false); }
  }, [busy]); // eslint-disable-line react-hooks/exhaustive-deps
  const voice = useVoice((t) => send(t, turns));
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [turns, busy]);
  const rate = async (i: number, v: number) => { setTurns((p) => p.map((t, j) => (j === i ? { ...t, rated: v } : t))); await rateCopilot(v, turns[i].provider ?? ""); };
  return (
    <aside className="glass-solid fixed inset-x-2 bottom-2 top-16 z-50 flex flex-col overflow-hidden sm:inset-x-auto sm:right-4 sm:w-[26rem]" aria-label="System AI">
      <header className="flex items-center justify-between gap-2 border-b border-ink/5 p-3">
        <div className="min-w-0"><h2 className="text-sm font-semibold">System AI</h2>
          <p className="text-xs text-mute">{ai === false ? "Built-in summary. Add GROQ_API_KEY (or GEMINI_API_KEY) to unlock full chat." : "Read-only. It cannot change anything or send mail."}</p></div>
        <div className="flex gap-1">
          {turns.length > 0 && (confirmClear
            ? <><button className="btn-ghost min-h-[36px] px-2 text-xs text-red" onClick={clear}>Delete chat?</button><button className="btn-ghost min-h-[36px] px-2 text-xs" onClick={() => setConfirmClear(false)}>Keep</button></>
            : <button className="btn-ghost min-h-[36px] px-2 text-xs" onClick={() => setConfirmClear(true)}>Clear Chat</button>)}
          <button className="btn-ghost min-h-[36px] px-2 text-xs" aria-pressed={voice.speak} onClick={() => voice.setSpeak(!voice.speak)}>{voice.speak ? "Voice on" : "Voice off"}</button>
          <button className="btn-ghost min-h-[36px] px-3" onClick={onClose} aria-label="Close">✕</button></div>
      </header>
      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3 text-sm">
        {!turns.length && <div className="flex flex-wrap gap-1.5">{CHIPS.map((c) => <button key={c} className="btn-ghost min-h-[36px] px-3 text-left text-xs" onClick={() => send(c, [])}>{c}</button>)}</div>}
        {turns.map((t, i) => (
          <div key={i} className={t.role === "user" ? "ml-8 rounded-xl bg-blue/10 p-2" : "mr-4 rounded-xl bg-white/70 p-2"}>
            <p className="whitespace-pre-wrap break-words">{t.content}</p>
            {t.role === "assistant" && <div className="mt-1 flex items-center gap-1 text-xs text-mute"><span>{t.provider}</span>
              {canSpeak && <button aria-label={playing === i ? "Stop listening" : "Listen to this reply"} aria-pressed={playing === i} className="btn-ghost min-h-[28px] px-2 text-xs" onClick={() => listen(i)}>{playing === i ? "■ Stop" : "🔊 Listen"}</button>}
              <button aria-label="Helpful" disabled={t.rated !== undefined} className={`px-1 ${t.rated === 1 ? "text-ok" : ""}`} onClick={() => rate(i, 1)}>👍</button>
              <button aria-label="Not helpful" disabled={t.rated !== undefined} className={`px-1 ${t.rated === -1 ? "text-red" : ""}`} onClick={() => rate(i, -1)}>👎</button></div>}
          </div>
        ))}
        {busy && <p className="text-xs text-mute">Reading the live system</p>}
        <div ref={end} />
      </div>
      <form className="flex gap-2 border-t border-ink/5 p-2" onSubmit={(e) => { e.preventDefault(); send(input, turns); }}>
        <button type="button" className={`btn-ghost min-h-[40px] px-3 ${voice.listening ? "text-red" : ""}`} aria-label={voice.listening ? "Stop microphone" : "Start microphone"} onClick={voice.listening ? voice.stop : voice.start}>{voice.listening ? "■" : "🎤"}</button>
        <input className="field min-w-0 flex-1" value={input} maxLength={500} onChange={(e) => setInput(e.target.value)} placeholder="Ask about the system" aria-label="Question" />
        <button className="btn-primary min-h-[40px] px-3" disabled={busy || !input.trim()}>Ask</button>
      </form>
    </aside>
  );
}
