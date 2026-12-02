/** Screen 6: Suppression, Lead Sending Mirror Sheet and Audit Log (SD16, SD20, DS2). */
import Link from "next/link";
import { AddSuppression } from "@/components/AddSuppression";
import { Card, Chip, Empty, Page, when } from "@/components/ui";
import { currentActor } from "@/lib/auth/current";
import { loadAudit, loadMirror, loadSuppression } from "@/lib/queries/records";

export default async function Records({ searchParams }: { searchParams: Promise<{ q?: string; sb?: string; ab?: string }> }) {
  const p = await searchParams;
  const q = (p.q ?? "").slice(0, 80);
  const { tenant } = await currentActor();
  const [sup, audit, mirror] = await Promise.all([
    loadSuppression(tenant, q, Number(p.sb) > 0 ? Number(p.sb) : undefined), loadAudit(tenant, Number(p.ab) > 0 ? Number(p.ab) : undefined), loadMirror(tenant)]);
  return (
    <Page title="Records" sub="Suppression list, the Lead Sending Mirror and the audit log. The audit log cannot be edited.">
      <Card title="Lead Sending Mirror Sheet" aside={<Chip tone={mirror.configured ? "ok" : "warn"}>{mirror.configured ? "Configured" : "Not configured"}</Chip>}>
        <p className="text-sm">Last export: <span className="font-medium">{when(mirror.exportedAt)}</span></p>
        <p className="mt-1 text-xs text-mute">Four tabs, no personal data. Refreshed by the hourly rollup.</p>
        {mirror.cmds.length > 0 && <p className="mt-2 text-xs text-mute">Recent queued actions: {mirror.cmds.map((c) => `${c.command} ${c.status}`).join(", ")}</p>}
      </Card>
      <Card title="Suppression list">
        <AddSuppression />
        <form className="mb-3 flex gap-2" action="/records"><input className="field" name="q" defaultValue={q} placeholder="Search email or domain" aria-label="Search suppression" /><button className="btn-primary">Search</button></form>
        {!sup.rows.length ? <Empty>No matching rows.</Empty> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[520px]"><thead><tr><th className="th">Value</th><th className="th">Scope</th><th className="th">Tier</th><th className="th">Reason</th><th className="th">Added</th></tr></thead>
            <tbody>{sup.rows.map((r) => <tr key={r.id} className="border-t border-ink/5"><td className="td break-all">{r.value}</td><td className="td">{r.scope}</td><td className="td"><Chip tone={r.suppression_tier === "GLOBAL" ? "fail" : "mute"}>{r.suppression_tier === "GLOBAL" ? "GLOBAL" : "TENANT"}</Chip></td><td className="td">{r.reason ?? "-"}</td><td className="td whitespace-nowrap">{when(r.created_at)}</td></tr>)}</tbody></table></div>
        )}
        {sup.next && <Link className="btn-ghost mt-3" href={`/records?q=${encodeURIComponent(q)}&sb=${sup.next}`}>Load older</Link>}
      </Card>
      <Card title="Audit log">
        {!audit.rows.length ? <Empty>No actions recorded yet.</Empty> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[560px]"><thead><tr><th className="th">When</th><th className="th">Who</th><th className="th">Action</th><th className="th">Target</th><th className="th">Result</th></tr></thead>
            <tbody>{audit.rows.map((r) => <tr key={r.id} className="border-t border-ink/5"><td className="td whitespace-nowrap">{when(r.created_at_utc)}</td><td className="td break-all">{r.actor_email}</td><td className="td">{r.action}</td><td className="td">{r.target_id ?? "-"}</td><td className="td">{String(r.metadata_json?.result ?? "-")}</td></tr>)}</tbody></table></div>
        )}
        {audit.next && <Link className="btn-ghost mt-3" href={`/records?ab=${audit.next}`}>Load older</Link>}
      </Card>
    </Page>
  );
}
