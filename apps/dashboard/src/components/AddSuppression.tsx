"use client";
/** Add to Suppression (Screen 6). One job: one value, one scope, queued for the worker. Tenant scoped, always. */
import { useState, useTransition } from "react";
import { addSuppression } from "@/actions/records";

const TEXT: Record<string, string> = {
  QUEUED: "Queued. The rule is live after the next worker run (about a minute).",
  ALREADY_QUEUED: "Already queued.",
  REJECTED_FREEMAIL: "Free-mail domains (gmail.com, yahoo.com ...) can never be domain-suppressed. Use Email scope for one address.",
  BAD_VALUE: "That does not look like a valid value for this scope.",
  BAD_SCOPE: "Pick Domain or Email.",
};

export function AddSuppression() {
  const [scope, setScope] = useState("DOMAIN");
  const [value, setValue] = useState("");
  const [code, setCode] = useState("");
  const [busy, start] = useTransition();
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    start(async () => {
      const out = await addSuppression(scope, value);
      setCode(out.code);
      if (out.code === "QUEUED" || out.code === "ALREADY_QUEUED") setValue("");
    });
  };
  return (
    <form className="mb-4 flex flex-wrap items-center gap-2" onSubmit={submit} aria-label="Add to suppression">
      <select className="field w-auto" value={scope} onChange={(e) => setScope(e.target.value)} aria-label="Scope">
        <option value="DOMAIN">Domain</option>
        <option value="EMAIL">Email</option>
      </select>
      <input className="field flex-1" style={{ minWidth: 200 }} value={value} onChange={(e) => setValue(e.target.value)} required maxLength={320}
        placeholder={scope === "DOMAIN" ? "company.com" : "person@company.com"} aria-label="Value to suppress" />
      <button className="btn-primary" disabled={busy || !value.trim()}>Add to Suppression</button>
      <span className="w-full text-xs text-mute" role="status">{code ? (TEXT[code] ?? "Could not queue.") : "Applies to this workspace only (TENANT_SCOPED)."}</span>
    </form>
  );
}
