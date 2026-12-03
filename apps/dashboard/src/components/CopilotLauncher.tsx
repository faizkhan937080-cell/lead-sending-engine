"use client";
/** Copilot launcher (PR #33). One job: a small floating "Ask System AI" button on every page that opens the chat panel. */
import { useState } from "react";
import { CopilotPanel } from "./CopilotPanel";

export function CopilotLauncher() {
  const [open, setOpen] = useState(false);
  return (
    <>
      {!open && <button className="btn-primary fixed bottom-4 right-4 z-40 min-h-[44px] rounded-full px-4 shadow-lg" onClick={() => setOpen(true)} aria-label="Ask System AI">Ask System AI</button>}
      {open && <CopilotPanel onClose={() => setOpen(false)} />}
    </>
  );
}
