/** Screen 4: Copy Studio + Copy Brain (PR #31). One job: edit what the engine writes, and see which angles earn replies. */
import { CopyBrainPanel } from "@/components/CopyBrainPanel";
import { CopyStudio } from "@/components/CopyStudio";
import { Page } from "@/components/ui";
import { currentActor } from "@/lib/auth/current";
import { loadStudio } from "@/lib/queries/copy-studio";

export default async function CopyPage({ searchParams }: { searchParams: Promise<{ angle?: string; kind?: string; lead?: string }> }) {
  const { tenant } = await currentActor();
  const [q, data] = await Promise.all([searchParams, loadStudio(tenant)]);
  return (
    <Page title="Copy Studio" sub="Edit the subjects, emails, follow-ups and footers the engine writes. If a template is off or missing, the built-in text is used.">
      <CopyStudio data={data} q={q} />
      <CopyBrainPanel tenant={tenant} />
    </Page>
  );
}
