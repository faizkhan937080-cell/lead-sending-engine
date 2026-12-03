"use client";
/** Bulk Add Mailboxes (SD3, SD4, DS3). One job: paste many lines, the server checks and adds each, the table shows ADDED / FAILED. */
import { useState, useTransition } from "react";
import { bulkAddMailboxes } from "@/actions/fleet";
import { Card, Chip } from "./ui";

type Result = { n: number; email: string; ok: boolean; reason: string };

export function BulkAddMailboxes() {
  const [results, setResults] = useState<Result[]>([]);
  const [note, setNote] = useState("");
  const [busy, start] = useTransition();
  const submit = (f: FormData) => start(async () => {
    const out = await bulkAddMailboxes(String(f.get("lines")));
    setResults(out.results);
    setNote("code" in out && out.code ? "Could not run. Sign in again and retry." : out.results.length ? "" : "Paste at least one line.");
  });
  return (
    <Card>
      <h2 className="text-sm font-semibold">Bulk Add Mailboxes (Multi-Line)</h2>
      <form action={submit} className="mt-2 space-y-2" autoComplete="off">
        <textarea className="field min-h-28 w-full font-mono text-xs" name="lines" spellCheck={false} autoComplete="off"
          placeholder={"email | app_password | display_name | region | daily_cap"} required />
        <p className="text-xs text-mute">One mailbox per line, up to 25. Region defaults to US and cap to 5; new mailboxes start in WARMUP. Passwords are checked live (SMTP, IMAP, DNS), then stored encrypted.</p>
        <button className="btn-primary" disabled={busy}>{busy ? "Checking mailboxes" : "Check and add all"}</button>
      </form>
      {note && <p className="mt-2 text-sm" role="status">{note}</p>}
      {results.length > 0 && (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs"><thead><tr><th className="pr-2">#</th><th className="pr-2">Mailbox</th><th>Result</th></tr></thead>
            <tbody>{results.map((r) => (
              <tr key={r.n}><td className="pr-2">{r.n}</td><td className="break-all pr-2">{r.email || "-"}</td><td className="break-words"><Chip tone={r.ok ? "ok" : "fail"}>{r.ok ? "ADDED" : "FAILED"}</Chip> <span className="text-mute">{r.reason}</span></td></tr>
            ))}</tbody></table>
        </div>
      )}
    </Card>
  );
}
