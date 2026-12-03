"use client";
/** Angle on/off switch (PR #31). One job: enable or disable a whole angle; disabled angles fall back to the built-in text. */
import { useTransition } from "react";
import { toggleCopyAngle } from "@/actions/copy-studio";

export function AngleSwitch({ angle, enabled }: { angle: string; enabled: boolean }) {
  const [busy, start] = useTransition();
  return (
    <button className="btn-ghost" disabled={busy} onClick={() => start(async () => { await toggleCopyAngle(angle, !enabled); })} aria-pressed={enabled}>
      {enabled ? "Enabled: tap to disable" : "Disabled: tap to enable"}
    </button>
  );
}
