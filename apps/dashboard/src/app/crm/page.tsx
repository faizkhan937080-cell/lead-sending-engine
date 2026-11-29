/** Screen 5: Mini CRM Deal Pipeline (C2, C4, C7). */
import { DealBoard, type Deal } from "@/components/DealBoard";
import { LinkedinTask } from "@/components/LinkedinTask";
import { Card, Page, Stat } from "@/components/ui";
import { currentActor } from "@/lib/auth/current";
import { loadCrm } from "@/lib/queries/crm";

export default async function Pipeline() {
  const { tenant } = await currentActor();
  const { deals, linkedin } = await loadCrm(tenant);
  const open = deals.filter((d) => !["WON", "LOST"].includes(d.deal_stage));
  const sum = (list: typeof deals, cur: string) => list.filter((d) => d.deal_currency === cur).reduce((a, d) => a + (d.amount ?? 0), 0);
  return (
    <Page title="Pipeline" sub="Interested, Call Booked, Proposal, Won, Lost. Each deal shows where it came from and which copy angle won it.">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Open deals" value={open.length} />
        <Stat label="Won" value={deals.filter((d) => d.deal_stage === "WON").length} />
        <Stat label="Open value" value={`$${sum(open, "USD").toLocaleString("en-US")}`} hint={`and ₹${sum(open, "INR").toLocaleString("en-IN")}`} />
        <Stat label="Won value" value={`$${sum(deals.filter((d) => d.deal_stage === "WON"), "USD").toLocaleString("en-US")}`} />
      </div>
      <Card title="LinkedIn manual notes (lead score 85+)">
        {linkedin.length ? <ul className="space-y-2">{linkedin.map((l) => <LinkedinTask key={l.id} id={l.id} name={l.company_name ?? l.full_name ?? `lead ${l.id}`} />)}</ul> : <p className="py-3 text-center text-sm text-mute">No notes to send.</p>}
      </Card>
      <DealBoard deals={deals as unknown as Deal[]} />
    </Page>
  );
}
