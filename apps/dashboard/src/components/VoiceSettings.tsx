"use client";
/** Voice Settings popover (PR #36): voice style + speed, remembered in this browser only. */
import { useEffect, useRef, useState } from "react";
import { SPEEDS, STYLES, type VoicePrefs, type VoiceStyle } from "@/lib/speech-voice";

export function VoiceSettings({ prefs, onChange }: { prefs: VoicePrefs; onChange: (p: VoicePrefs) => void }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const off = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", off); return () => document.removeEventListener("mousedown", off);
  }, [open]);
  return (
    <div ref={box} className="relative">
      <button className="btn-ghost min-h-[36px] px-2 text-xs" aria-expanded={open} aria-haspopup="dialog" onClick={() => setOpen(!open)}>Voice Settings ▾</button>
      {open && (
        <div role="dialog" aria-label="Voice settings" className="absolute right-0 top-10 z-10 w-60 space-y-3 rounded-xl border border-line bg-white p-3 shadow-pop">
          <label className="block text-xs font-medium text-mute">Voice style
            <select className="field mt-1 w-full" value={prefs.style} onChange={(e) => onChange({ ...prefs, style: e.target.value as VoiceStyle })}>
              {(Object.keys(STYLES) as VoiceStyle[]).map((k) => <option key={k} value={k}>{STYLES[k].label}</option>)}
            </select></label>
          <div><p className="text-xs font-medium text-mute">Speed</p>
            <div className="mt-1 flex gap-1">{SPEEDS.map((s) => (
              <button key={s} aria-pressed={prefs.speed === s} onClick={() => onChange({ ...prefs, speed: s })}
                className={`num min-h-[32px] flex-1 rounded-lg border text-xs ${prefs.speed === s ? "border-blue bg-blue text-white" : "border-line bg-white text-ink hover:bg-slate-50"}`}>{s}x</button>))}</div></div>
        </div>)}
    </div>
  );
}
