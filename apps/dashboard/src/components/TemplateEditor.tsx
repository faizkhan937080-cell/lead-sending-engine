"use client";
/** One Copy Studio template (PR #31). One job: edit with a live word meter, spam and placeholder highlights, and a preview BEFORE saving. */
import { useState, useTransition } from "react";
import { removeCopyTemplate, saveCopyTemplate, toggleCopyTemplate } from "@/actions/copy-studio";
import { issues, lint, SPAM_RE, type Kind } from "@/lib/copy-lint";
import { meter, preview, words, type Sample } from "@/lib/copy-preview";
import { Chip } from "./ui";

const TEXT: Record<string, string> = { SAVED: "Saved. The next email uses it.", FAILS_L6_CHECK: "Not saved: fix the red items first.", NOT_FOUND: "Not found.", BAD_INPUT: "Not saved: bad input." };

/** Spam words and broken %placeholders% shown in red inside the text. */
function Marked({ text }: { text: string }) {
  const parts = text.split(new RegExp(`(${SPAM_RE.source}|%[A-Za-z_]+%|[{}])`, "gi"));
  const l = lint(text);
  return (
    <p className="whitespace-pre-wrap break-words rounded-lg bg-white/60 p-2 text-xs" aria-label="Highlighted text">
      {parts.map((p, i) => {
        const bad = (p.startsWith("%") && l.badPlaceholders.includes(p.slice(1, -1))) || l.spam.includes(p.toLowerCase()) || (!l.bracesOk && /^[{}]$/.test(p));
        return bad ? <mark key={i} className="rounded bg-red/20 px-0.5">{p}</mark> : <span key={i}>{p}</span>;
      })}
    </p>
  );
}

export type Props = { id: number | null; angle: string; kind: Kind; initial: string; enabled?: boolean; sample: Sample };

export function TemplateEditor({ id, angle, kind, initial, enabled = true, sample }: Props) {
  const [body, setBody] = useState(initial);
  const [msg, setMsg] = useState("");
  const [busy, start] = useTransition();
  const l = lint(body);
  const shown = preview(kind, body, sample);
  const m = meter(kind, words(shown));
  const run = (fn: () => Promise<{ code: string }>, ok?: () => void) => start(async () => { const o = await fn(); setMsg(TEXT[o.code] ?? o.code.toLowerCase()); if (o.code === "SAVED") ok?.(); });
  return (
    <li className={`space-y-2 rounded-lg border border-ink/5 bg-white/40 p-3 ${enabled ? "" : "opacity-60"}`}>
      <textarea className="field min-h-24 w-full font-mono text-xs" value={body} maxLength={2000} onChange={(e) => setBody(e.target.value)} aria-label={`${kind} template`} />
      <div className="flex flex-wrap items-center gap-2 text-xs">
        {m && <Chip tone={m.level}>{m.text}</Chip>}
        <Chip tone={l.ok ? "ok" : "fail"}>{l.ok ? "L6 clean" : `${issues(l).length} problem(s)`}</Chip>
      </div>
      {!l.ok && <ul className="list-disc pl-5 text-xs text-red">{issues(l).map((x) => <li key={x}>{x}</li>)}</ul>}
      {!l.ok && <Marked text={body} />}
      <details><summary className="cursor-pointer text-xs font-medium text-blue">Live preview</summary>
        <p className="mt-1 whitespace-pre-wrap rounded-lg bg-white/60 p-2 text-xs">{shown}</p></details>
      <div className="flex flex-wrap items-center gap-2">
        <button className="btn-primary" disabled={busy || !l.ok || body === initial} onClick={() => run(() => saveCopyTemplate(id, angle, kind, body), () => id === null && setBody(""))}>{id ? "Save changes" : "Add template"}</button>
        {id !== null && <button className="btn-ghost" disabled={busy} onClick={() => run(() => toggleCopyTemplate(id, !enabled))}>{enabled ? "Disable" : "Enable"}</button>}
        {id !== null && <button className="btn-ghost" disabled={busy} onClick={() => confirm("Delete this template? The engine falls back to its built-in text if none are left.") && run(() => removeCopyTemplate(id))}>Delete</button>}
        <span className="text-xs text-mute" role="status">{msg}</span>
      </div>
    </li>
  );
}
