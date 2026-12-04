"use client";
/** AI Auto-Reply switch (PR #39, RB1). One job: ONE prominent two-state control at any level (global, mailbox, thread). Never hidden in a menu. */
import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { setToggle } from "@/actions/reply-brain";
import type { Level, Mode } from "@/lib/services/ai-reply";

export function AiToggle({ level, refId = "", mode, label, demo, compact }: { level: Level; refId?: string | number; mode: Mode; label?: string; demo?: boolean; compact?: boolean }) {
  const router = useRouter();
  const [shown, setShown] = useState<Mode>(mode);
  const [busy, start] = useTransition();
  const on = shown === "AI_AUTO";
  const flip = () => {
    const next: Mode = on ? "MANUAL" : "AI_AUTO";
    setShown(next);
    if (!demo) start(async () => { const r = await setToggle(level, String(refId), next); if (r.code === "AI_AUTO_ON" || r.code === "MANUAL_ON") router.refresh(); else setShown(mode); });
  };
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={`${label ?? level} AI auto-reply`} disabled={busy} onClick={flip} title={on ? "Switch to Manual Reply Mode" : "Switch to AI Auto-Reply"}
      className={`inline-flex min-h-[40px] items-center gap-2 rounded-xl border px-3 text-sm font-semibold transition ${on ? "border-ok bg-ok/15 text-ok" : "border-line bg-sub text-ink"} ${compact ? "min-h-[34px] px-2 text-xs" : ""}`}>
      <span className={`inline-block h-3 w-3 rounded-full ${on ? "bg-ok" : "bg-mute"}`} aria-hidden="true" />
      {label && <span className="font-normal text-mute">{label}</span>}
      {on ? "AI Auto-Reply: ON" : "Manual Reply Mode"}
    </button>
  );
}
