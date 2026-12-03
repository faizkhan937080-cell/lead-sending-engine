/** Screen 2: Unified Reply Inbox, Untracked and Subsequences (SD2, SD11-SD13, SD15, SD21). */
import Link from "next/link";
import { InboxList } from "@/components/InboxList";
import { NtfyStatus } from "@/components/NtfyStatus";
import { Page } from "@/components/ui";
import { ntfyTarget } from "@/lib/ntfy";
import { currentActor } from "@/lib/auth/current";
import { isView, loadInbox, VIEWS, viewCounts, type ViewKey } from "@/lib/queries/inbox";

export default async function Inbox({ searchParams }: { searchParams: Promise<{ view?: string; before?: string }> }) {
  const q = await searchParams;
  const view: ViewKey = q.view && isView(q.view) ? q.view : "interested";
  const before = Number(q.before) > 0 ? Number(q.before) : undefined;
  const { tenant } = await currentActor();
  const [list, counts] = await Promise.all([loadInbox(tenant, view, before), viewCounts(tenant)]);
  return (
    <Page title="Replies" sub="Real replies only. Reply within 30 minutes; green under 15, amber to 30, red after.">
      <NtfyStatus connected={ntfyTarget() !== null} />
      <nav className="flex gap-2 overflow-x-auto pb-1" aria-label="Saved views">
        {(Object.keys(VIEWS) as ViewKey[]).map((k) => (
          <Link key={k} href={`/inbox?view=${k}`} className={`whitespace-nowrap rounded-lg px-3 py-2 text-sm ${k === view ? "bg-blue text-white" : "glass text-ink"}`}>
            {VIEWS[k]} <span className="opacity-70">{counts[k]}</span>
          </Link>
        ))}
      </nav>
      <InboxList rows={list.items} />
      {list.next && <Link className="btn-ghost" href={`/inbox?view=${view}&before=${list.next}`}>Load older</Link>}
    </Page>
  );
}
