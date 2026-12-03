/** Screen 3: Mailbox Fleet, Incubation and 14-Day Spam Health (SD3, SD4, SD14, DS3). */
import { AddSenderModal } from "@/components/AddSenderModal";
import { BulkAddMailboxes } from "@/components/BulkAddMailboxes";
import { MailboxCard } from "@/components/MailboxCard";
import { Empty, Page } from "@/components/ui";
import { currentActor } from "@/lib/auth/current";
import { dnsFor } from "@/lib/mail/dns-cache";
import { loadFleet } from "@/lib/queries/fleet";
import { loadFleetDetail } from "@/lib/queries/fleet-detail";

export const maxDuration = 60;

export default async function Fleet() {
  const { tenant } = await currentActor();
  const fleet = await loadFleet(tenant);
  const detail = await loadFleetDetail(tenant);
  const dns = await dnsFor(fleet.map((s) => s.domain));
  return (
    <Page title="Mailboxes" sub="Health score, warm-up scheduler, graduation progress and delivery telemetry for every mailbox.">
      <div><AddSenderModal /></div>
      <BulkAddMailboxes />
      {!fleet.length && <Empty>No mailboxes yet. Add the first one.</Empty>}
      <div className="grid grid-cols-[minmax(0,1fr)] gap-3 md:grid-cols-2">
        {fleet.map((s) => <MailboxCard key={s.id} s={s} d={detail(s.id)} dns={dns[s.domain]} />)}
      </div>
    </Page>
  );
}
