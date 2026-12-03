/** Copy Brain panel (B6, C7, CQ9, L6). One job: angle leaderboard, COPY_ERROR queue and verified proof under the Copy Studio. */
import { readFileSync } from "node:fs";
import { Card, Chip, Empty } from "@/components/ui";
import { loadCopy, reasonText, verifiedStudies } from "@/lib/queries/copy";

const MIN = 30;
function studies() {
  try {
    return verifiedStudies(JSON.parse(readFileSync(process.env.CASE_STUDIES_PATH || "../../config/case_studies.json", "utf8")));
  } catch {
    return [];
  }
}

export async function CopyBrainPanel({ tenant }: { tenant: string }) {
  const { angles, errors } = await loadCopy(tenant);
  const rate = (a: { sent: number; positive: number }) => (a.sent ? (100 * a.positive) / a.sent : 0);
  const ranked = angles.filter((a) => !a.retired && a.sent >= MIN).sort((x, y) => rate(y) - rate(x) || y.sent - x.sent);
  const role = (a: (typeof angles)[number]) =>
    a.retired || (a.sent >= MIN && a.optouts / a.sent > 0.03) ? "Auto-Retired" : ranked[0]?.angle_id === a.angle_id ? "Winner 70%" : ranked.includes(a) ? "Variation 20%" : "Explore 10%";
  const proof = studies();
  return (
    <div className="space-y-4">
      <div><h2 className="text-lg font-semibold tracking-tight">Copy Brain</h2><p className="text-sm text-mute">Which angles earn replies. 70% winner, 20% variations, 10% explore. An angle above 3% opt-out is retired.</p></div>
      <Card title="Angle leaderboard">
        {!angles.length ? <Empty>No sends measured yet.</Empty> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[560px]">
            <thead><tr><th className="th">Angle</th><th className="th">Role</th><th className="th">Sent</th><th className="th">Positive %</th><th className="th">Booked</th><th className="th">Pipeline</th></tr></thead>
            <tbody>{[...angles].sort((x, y) => rate(y) - rate(x)).map((a) => (
              <tr key={a.angle_id} className="border-t border-ink/5"><td className="td font-medium">{a.angle_id}</td>
                <td className="td"><Chip tone={role(a) === "Auto-Retired" ? "fail" : role(a).startsWith("Winner") ? "ok" : "mute"}>{role(a)}</Chip></td>
                <td className="td">{a.sent}</td><td className="td">{rate(a).toFixed(1)}%</td><td className="td">{a.booked}</td><td className="td">${a.pipeline.toLocaleString("en-US")}</td></tr>
            ))}</tbody></table></div>
        )}
      </Card>
      <div className="grid gap-3 lg:grid-cols-2">
        <Card title="COPY_ERROR queue" aside={<Chip tone={errors.length ? "fail" : "ok"}>{errors.length}</Chip>}>
          {!errors.length ? <Empty>No copy errors.</Empty> : (
            <ul className="space-y-2">{errors.map((e) => (
              <li key={e.id} className="rounded-lg bg-white/60 p-3 text-sm"><div className="font-medium">{e.company_name ?? `Lead ${e.lead_id}`}, touch {e.touch_number}</div>
                <div className="text-xs text-mute">{reasonText(e.copy_error_reason)} Fix the lead fields and it retries.</div></li>
            ))}</ul>
          )}
        </Card>
        <Card title="Verified proof (case studies)">
          {!proof.length ? <Empty>No verified case studies. Emails use the free 1-screenshot audit line.</Empty> : (
            <ul className="space-y-2">{proof.map((p, i) => <li key={i} className="rounded-lg bg-white/60 p-3 text-sm"><Chip>{p.industry}</Chip> We helped {p.peer} {p.result}.</li>)}</ul>
          )}
        </Card>
      </div>
    </div>
  );
}
