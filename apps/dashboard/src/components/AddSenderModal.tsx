"use client";
/** Add New Sender (SD4, DS3). One job: collect the app password once; the server checks login + DNS, then encrypts. */
import { useState, useTransition } from "react";
import { addSender } from "@/actions/fleet";
import { Modal } from "./Modal";

const WORDS: Record<string, string> = {
  SENDER_ADDED: "Sender added. It starts in incubation.", SMTP_FAILED: "SMTP login failed. Check the app password.", IMAP_FAILED: "IMAP login failed. Turn IMAP on in the mailbox.",
  DNS_FAILED: "SPF, DKIM, DMARC or Spamhaus check failed for this domain.", UNSUPPORTED: "This mailbox type is not supported yet (Outlook / Microsoft).",
  BAD_EMAIL: "Enter a valid email.", BAD_PROVIDER: "Pick a provider.", BAD_POOL: "Pick a region.", BAD_PASSWORD: "Enter the app password.", ALREADY_EXISTS: "This mailbox is already added.",
};

export function AddSenderModal({ open: ext, onOpenChange }: { open?: boolean; onOpenChange?: (v: boolean) => void } = {}) {
  const [own, setOwn] = useState(false);
  const controlled = ext !== undefined;
  const open = controlled ? ext : own;
  const setOpen = (v: boolean) => (controlled ? onOpenChange?.(v) : setOwn(v));
  const [msg, setMsg] = useState("");
  const [busy, start] = useTransition();
  const submit = (f: FormData) => start(async () => {
    const out = await addSender({ email: String(f.get("email")), provider: String(f.get("provider")), geoPool: String(f.get("geoPool")), displayName: String(f.get("displayName")), password: String(f.get("password")) });
    setMsg(WORDS[out.code] ?? "Could not add the sender.");
    if (out.code === "SENDER_ADDED") setOpen(false);
  });
  return (
    <>
      {!controlled && <button className="btn-primary" onClick={() => { setMsg(""); setOpen(true); }}>Add New Sender</button>}
      <Modal open={open} title="Add New Sender" onClose={() => setOpen(false)}>
        <form action={submit} className="space-y-3" autoComplete="off">
          <input className="field" name="email" type="email" placeholder="Mailbox email" required />
          <input className="field" name="displayName" placeholder="Display name" maxLength={80} />
          <div className="grid grid-cols-2 gap-2">
            <select className="field" name="provider" defaultValue="gmail" aria-label="Provider"><option value="gmail">Gmail</option><option value="google_workspace">Google Workspace</option><option value="zoho">Zoho</option><option value="yahoo">Yahoo</option></select>
            <select className="field" name="geoPool" defaultValue="US" aria-label="Region"><option>US</option><option>IN</option><option>UK</option></select>
          </div>
          <input className="field" name="password" type="password" placeholder="App password (stored encrypted, never shown again)" required autoComplete="new-password" />
          <p className="text-xs text-mute">We log in over SMTP and IMAP and check SPF, DKIM, DMARC and Spamhaus first. Nothing is saved unless all pass.</p>
          {msg && <p className="text-sm" role="status">{msg}</p>}
          <div className="flex justify-end gap-2"><button type="button" className="btn-ghost" onClick={() => setOpen(false)}>Cancel</button><button className="btn-primary" disabled={busy}>{busy ? "Checking" : "Check and add"}</button></div>
        </form>
      </Modal>
    </>
  );
}
