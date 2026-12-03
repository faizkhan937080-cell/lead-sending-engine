/** Copy Studio (PR #31). One job: pick an angle and a template type, then edit, add, preview and switch templates. */
import Link from "next/link";
import { KINDS, isKind, type Kind } from "@/lib/copy-lint";
import { SAMPLE } from "@/lib/copy-preview";
import type { loadStudio } from "@/lib/queries/copy-studio";
import { AngleSwitch } from "./AngleSwitch";
import { TemplateEditor } from "./TemplateEditor";
import { Card, Chip, Empty } from "./ui";

type Studio = Awaited<ReturnType<typeof loadStudio>>;
const href = (angle: string, kind: string, lead?: number | null) => `/copy?angle=${angle}&kind=${kind}${lead ? `&lead=${lead}` : ""}`;
const tab = (on: boolean) => `whitespace-nowrap rounded-lg px-3 py-1.5 text-sm ${on ? "bg-blue text-white" : "bg-white/60 text-mute hover:bg-white"}`;

export function CopyStudio({ data, q }: { data: Studio; q: { angle?: string; kind?: string; lead?: string } }) {
  const angle = data.angles.find((a) => a.angle_key === q.angle) ?? data.angles[0];
  if (!angle) return <Card title="Copy Studio"><Empty>No angles yet. They appear after migration 017 is applied.</Empty></Card>;
  const kind: Kind = q.kind && isKind(q.kind) ? q.kind : "email1";
  const lead = data.leads.find((l) => String(l.id) === q.lead);
  const sample = lead ? { first: lead.first, company: lead.company } : SAMPLE;
  const rows = data.templates.filter((t) => t.angle_key === angle.angle_key && t.kind === kind);
  const meta = KINDS.find((k) => k.kind === kind)!;
  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {data.angles.map((a) => (
          <Link key={a.angle_key} href={href(a.angle_key, kind, lead?.id)} className={`glass block p-3 ${a.angle_key === angle.angle_key ? "ring-2 ring-blue" : ""}`}>
            <div className="flex items-start justify-between gap-2"><span className="text-sm font-semibold">{a.label}</span><Chip tone={a.enabled ? "ok" : "mute"}>{a.enabled ? "On" : "Off"}</Chip></div>
            <div className="mt-2 grid grid-cols-3 gap-1 text-center text-xs"><div><b>{a.sent}</b><div className="text-mute">Sent</div></div><div><b>{a.replies}</b><div className="text-mute">Replies</div></div><div><b>{a.positivePct}%</b><div className="text-mute">Positive</div></div></div>
          </Link>
        ))}
      </div>
      <Card title={angle.label} aside={<AngleSwitch angle={angle.angle_key} enabled={angle.enabled} />}>
        <nav className="mb-3 flex gap-1 overflow-x-auto" aria-label="Template type">
          {KINDS.map((k) => <Link key={k.kind} href={href(angle.angle_key, k.kind, lead?.id)} className={tab(k.kind === kind)}>{k.label}</Link>)}
        </nav>
        <p className="mb-2 text-xs text-mute">{meta.hint} Placeholders: %observation% %why% %offer% %proof% %ask% %company% %area% %cta%. Spintax: {"{one|two}"}.</p>
        <p className="mb-3 flex flex-wrap items-center gap-1.5 text-xs text-mute">Preview lead:
          <Link href={href(angle.angle_key, kind)} className={tab(!lead)}>Sample</Link>
          {data.leads.slice(0, 5).map((l) => <Link key={l.id} href={href(angle.angle_key, kind, l.id)} className={tab(lead?.id === l.id)}>{l.company.slice(0, 18)}</Link>)}</p>
        <ul className="space-y-3">
          {rows.map((t) => <TemplateEditor key={`${t.id}-${t.body.length}`} id={t.id} angle={t.angle_key} kind={kind} initial={t.body} enabled={t.enabled} sample={sample} />)}
          <TemplateEditor key={`new-${kind}-${angle.angle_key}`} id={null} angle={angle.angle_key} kind={kind} initial="" sample={sample} />
        </ul>
        {!rows.length && <p className="mt-2 text-xs text-mute">No templates here. The engine uses the shared default angle, then its built-in text.</p>}
      </Card>
    </div>
  );
}
