/** Screen 4: Copy Studio + Copy Brain (PR #31). One job: edit what the engine writes, and see which angles earn replies. */
import { Dropdown } from "@/components/Dropdown";
import { CopyBrainPanel } from "@/components/CopyBrainPanel";
import { CopyStudio } from "@/components/CopyStudio";
import { Page } from "@/components/ui";
import { currentActor } from "@/lib/auth/current";
import { KINDS } from "@/lib/copy-lint";
import { loadStudio } from "@/lib/queries/copy-studio";

export default async function CopyPage({ searchParams }: { searchParams: Promise<{ angle?: string; kind?: string; lead?: string }> }) {
  const { tenant } = await currentActor();
  const [q, data] = await Promise.all([searchParams, loadStudio(tenant)]);
  return (
    <Page title="Copy Studio" sub="Edit the subjects, emails, follow-ups and footers the engine writes. If a template is off or missing, the built-in text is used."
      controls={<>
        <Dropdown label="Angle" items={data.angles.map((a) => ({ label: a.label, href: `/copy?angle=${a.angle_key}&kind=${q.kind ?? "email1"}`, checked: a.angle_key === (q.angle ?? data.angles[0]?.angle_key) }))} />
        <Dropdown label="Stage" items={KINDS.map((k) => ({ label: k.label, href: `/copy?angle=${q.angle ?? data.angles[0]?.angle_key ?? ""}&kind=${k.kind}`, checked: k.kind === (q.kind ?? "email1") }))} />
      </>}>
      <CopyStudio data={data} q={q} />
      <CopyBrainPanel tenant={tenant} />
    </Page>
  );
}
