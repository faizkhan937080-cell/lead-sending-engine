"use client";
/** Bulk Add Mailboxes (SD3, SD4, DS3). One job: paste many lines, the server checks and adds each, the table shows ADDED / FAILED. */
import { useState, useTransition } from "react";
import { bulkAddMailboxes } from "@/actions/fleet";
import { Card, Chip } from "./ui";

import { summary, type Receipt } from "@/lib/services/bulk-receipt";

type Result = { n: number; ok: boolean; receipt: Receipt };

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
        <p className="text-xs text-mute">One mailbox per line, up to 25 (extra lines are listed as FAILED, never dropped). Region defaults to US and cap to 5; new mailboxes start in WARMUP. Passwords are checked live (SMTP, IMAP, DNS), then stored encrypted.</p>
        <button className="btn-primary" disabled={busy}>{busy ? "Checking mailboxes" : "Check and add all"}</button>
      </form>
      {note && <p className="mt-2 text-sm" role="status">{note}</p>}
      {results.length > 0 && (
        <div className="mt-3 space-y-2 overflow-x-auto">
          <p className="text-sm font-medium" role="status">{summary(results.map((r) => r.receipt))}</p>
          <table className="w-full text-left text-xs"><thead><tr><th className="pr-2">Line</th><th className="pr-2">Mailbox</th><th className="pr-2">Result</th><th className="pr-2">Stage</th><th>Reason</th></tr></thead>
            <tbody>{results.map(({ receipt: r }) => (
              <tr key={r.line_number}><td className="pr-2">{r.line_number}</td><td className="break-all pr-2">{r.masked_email}</td><td className="pr-2"><Chip tone={r.status === "ADDED" ? "ok" : "fail"}>{r.status}</Chip></td>
                <td className="pr-2 text-mute">{r.stage.replace("_", " ")}</td><td className="break-words text-mute">{r.reason_plain}</td></tr>
            ))}</tbody></table>
        </div>
      )}
    </Card>
  );
}
