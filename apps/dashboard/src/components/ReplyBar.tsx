"use client";
/** Bottom action bar of an AI reply (PR #36): Play / Pause / Stop, Copy, thumbs. */
import { useState } from "react";

type Props = { text: string; canSpeak: boolean; state: "idle" | "playing" | "paused"; rated?: number; onPlay: () => void; onPause: () => void; onStop: () => void; onRate: (v: number) => void };
const ic = "btn-ghost min-h-[32px] min-w-[32px] px-2 text-xs";

export function ReplyBar({ text, canSpeak, state, rated, onPlay, onPause, onStop, onRate }: Props) {
  const [copied, setCopied] = useState(false);
  const copy = async () => { try { await navigator.clipboard.writeText(text); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch { /* ignore */ } };
  return (
    <div className="mt-2 flex flex-wrap items-center gap-0.5 border-t border-line pt-1.5 text-mute">
      {canSpeak && (state === "playing"
        ? <button className={ic} aria-label="Pause" onClick={onPause}>⏸</button>
        : <button className={ic} aria-label={state === "paused" ? "Resume" : "Listen to this reply"} onClick={onPlay}>▶ <span className="ml-1">Listen</span></button>)}
      {canSpeak && state !== "idle" && <button className={ic} aria-label="Stop" onClick={onStop}>■</button>}
      <button className={ic} aria-label="Copy reply" onClick={copy}>{copied ? "Copied" : "Copy"}</button>
      <button aria-label="Helpful" disabled={rated !== undefined} className={`${ic} ${rated === 1 ? "text-ok" : ""}`} onClick={() => onRate(1)}>👍</button>
      <button aria-label="Not helpful" disabled={rated !== undefined} className={`${ic} ${rated === -1 ? "text-red" : ""}`} onClick={() => onRate(-1)}>👎</button>
    </div>
  );
}
