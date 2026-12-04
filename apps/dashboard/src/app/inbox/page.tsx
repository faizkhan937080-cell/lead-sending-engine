/** Screen 2: Unified Reply Inbox, Untracked and Subsequences (SD2, SD11-SD13, SD15, SD21). */
import Link from "next/link";
import { Dropdown } from "@/components/Dropdown";
import { SampleInbox } from "@/components/SampleInbox";
import { InboxList } from "@/components/InboxList";
import { NtfyStatus } from "@/components/NtfyStatus";
import { Page } from "@/components/ui";
import { isMode, MODES, type Mode } from "@/lib/inbox-samples";
import { loadNtfy } from "@/lib/queries/ntfy-status";
import { currentActor } from "@/lib/auth/current";
import { isView, loadInbox, VIEWS, viewCounts, type ViewKey } from "@/lib/queries/inbox";

export default async function Inbox({ searchParams }: { searchParams: Promise<{ view?: string; before?: string; mode?: string }> }) {
  const q = await searchParams;
  const view: ViewKey = q.view && isView(q.view) ? q.view : "interested";
  const mode: Mode = q.mode && isMode(q.mode) ? q.mode : "live";
  const before = Number(q.before) > 0 ? Number(q.before) : undefined;
  const { tenant } = await currentActor();
  const [list, counts, ntfy] = await Promise.all([mode === "live" ? loadInbox(tenant, view, before) : null, mode === "live" ? viewCounts(tenant) : null, loadNtfy(tenant)]);
  return (
    <Page title="Replies" sub="Real replies only. Reply within 30 minutes; green under 15, amber to 30, red after."
      controls={<>
        {mode === "live" && counts && <Dropdown label={`Filter: ${VIEWS[view]}`} items={(Object.keys(VIEWS) as ViewKey[]).map((k) => ({ label: `${VIEWS[k]} (${counts[k]})`, href: `/inbox?view=${k}`, checked: k === view }))} />}
        {mode === "live" && counts && <Link className={view === "bots" ? "btn" : "btn-ghost"} href="/inbox?view=bots">Automated / Bots ({counts.bots})</Link>}
        <Dropdown label="Preview Mode" items={MODES.map((m) => ({ label: m.label, href: m.key === "live" ? "/inbox" : `/inbox?mode=${m.key}`, checked: m.key === mode }))} />
      </>}>
      <NtfyStatus connected={ntfy.connected} dashboard={ntfy.dashboard} />
      {mode !== "live" ? <SampleInbox key={mode} mode={mode} /> : (<>
        <InboxList rows={list!.items} />
        {list!.next && <Link className="btn-ghost" href={`/inbox?view=${view}&before=${list!.next}`}>Load older</Link>}
      </>)}
    </Page>
  );
}
