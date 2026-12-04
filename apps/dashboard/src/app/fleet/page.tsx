/** Screen 3: Mailbox Fleet, Incubation and 14-Day Spam Health (SD3, SD4, SD14, DS3, PR #32). */
import { AddMenu } from "@/components/AddMenu";
import { FleetTable, type FleetRow } from "@/components/FleetTable";
import { MailboxDetail } from "@/components/MailboxDetail";
import { Page } from "@/components/ui";
import { currentActor } from "@/lib/auth/current";
import { healthScore, stageText, tierOf, tierTone, type Health } from "@/lib/health";
import { dnsFor } from "@/lib/mail/dns-cache";
import { loadFleet } from "@/lib/queries/fleet";
import { loadFleetDetail } from "@/lib/queries/fleet-detail";

export const maxDuration = 60;

export default async function Fleet() {
  const { tenant } = await currentActor();
  const fleet = await loadFleet(tenant);
  const detail = await loadFleetDetail(tenant);
  const dns = await dnsFor(fleet.map((s) => s.domain));
  const rows: FleetRow[] = fleet.map((s) => {
    const d = detail(s.id);
    const h: Health = { status: s.status, warmupDay: s.warmup_day, checks: d.checks, spanDays: d.spanDays, inboxPct: d.inboxPct, bouncePct: s.bouncePct, spamPct: d.spamPct };
    const tier = tierOf(h);
    return { id: s.id, email: s.email, status: s.status, stage: stageText(h), tone: tierTone(tier), tier, score: healthScore(h), today: s.daily_sent_utc, cap: s.cap, wu: d.wuSent, peer: d.peerReplies, spam: d.spamPct, limit: s.daily_limit, ceiling: s.ceiling,
      detail: <MailboxDetail s={s} d={d} h={h} dns={dns[s.domain]} /> };
  });
  return (
    <Page title="Mailboxes" sub="Health score, warm-up stage and daily use for every mailbox. Open Actions for pause, cap, scheduler or remove." controls={<AddMenu />}>
      <FleetTable rows={rows} />
    </Page>
  );
}
