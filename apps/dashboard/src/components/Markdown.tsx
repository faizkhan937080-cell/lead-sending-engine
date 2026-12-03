/** Tiny safe markdown for AI replies (PR #36): headings, bold, code, bullets. Builds React nodes only, never raw HTML. */
import type { ReactNode } from "react";

function inline(s: string, k: string): ReactNode[] {
  return s.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).filter(Boolean).map((p, i) =>
    p.startsWith("**") && p.endsWith("**") && p.length > 4 ? <strong key={`${k}${i}`} className="font-semibold text-ink">{p.slice(2, -2)}</strong>
    : p.startsWith("`") && p.endsWith("`") && p.length > 2 ? <code key={`${k}${i}`} className="rounded-md bg-slate-100 px-1 py-0.5 font-mono text-[12px] text-indigo">{p.slice(1, -1)}</code>
    : <span key={`${k}${i}`}>{p}</span>);
}

export function Markdown({ text }: { text: string }) {
  const out: ReactNode[] = []; let list: ReactNode[] = [];
  const flush = () => { if (list.length) { out.push(<ul key={`u${out.length}`} className="my-1 list-disc space-y-0.5 pl-5 marker:text-blue">{list}</ul>); list = []; } };
  text.split("\n").forEach((raw, i) => {
    const line = raw.trimEnd(), bullet = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/), head = line.match(/^#{1,4}\s+(.*)$/);
    if (bullet) { list.push(<li key={i}>{inline(bullet[1], `l${i}`)}</li>); return; }
    flush();
    if (head) out.push(<h3 key={i} className="mt-2 font-display text-[15px] font-semibold text-ink first:mt-0">{inline(head[1], `h${i}`)}</h3>);
    else if (line.trim()) out.push(<p key={i} className="my-1 first:mt-0">{inline(line, `p${i}`)}</p>);
  });
  flush();
  return <div className="break-words font-sans text-[14px] leading-[1.6]">{out}</div>;
}
