"use client";
/** Direct reply (PR #27). One job: type one human reply; the worker sends it threaded from the same mailbox and locks the lead. */
import { useState, useTransition } from "react";
import { sendHumanReply } from "@/actions/inbox";
import { Confirm } from "./Modal";

export function ReplyBox({ id, mailbox, locked, onDone }: { id: number; mailbox: string | null; locked: boolean; onDone: (code: string) => void }) {
  const [body, setBody] = useState("");
  const [ask, setAsk] = useState(false);
  const [busy, start] = useTransition();
  return (
    <div className="space-y-2">
      <div className="text-xs font-semibold uppercase tracking-wide text-mute">Your reply {mailbox ? `(from ${mailbox})` : ""}</div>
      <textarea className="field min-h-[110px] w-full" maxLength={2000} value={body} onChange={(e) => setBody(e.target.value)} aria-label="Reply text" placeholder="Type your reply" />
      <button className="btn-primary" disabled={!body.trim() || busy} onClick={() => setAsk(true)}>Send Reply</button>
      <Confirm open={ask} title="Send this reply?" busy={busy} action="Send" onClose={() => setAsk(false)}
        body={locked ? "This lead is already locked to you." : "Sent from the same mailbox in the same thread. After this the lead is locked to you and no automatic mail goes out again."}
        onConfirm={() => start(async () => { const r = await sendHumanReply(id, body); setAsk(false); if (r.code === "QUEUED") setBody(""); onDone(r.code); })} />
    </div>
  );
}
