"use client";
/** Workspace Switcher (SD16). One job: let a SUPER_ADMIN pick another tenant; the server re-checks everything. */
import { useRouter } from "next/navigation";
import { useTransition } from "react";
import { switchWorkspace } from "@/actions/system";

export function WorkspaceSwitcher({ current, options }: { current: string; options: string[] }) {
  const router = useRouter();
  const [busy, start] = useTransition();
  if (options.length < 2) return null;
  return (
    <select className="field min-h-[36px] max-w-[9rem] py-0 text-xs" aria-label="Workspace" value={current} disabled={busy}
      onChange={(e) => start(async () => { await switchWorkspace(e.target.value); router.refresh(); })}>
      {options.map((t) => <option key={t} value={t}>{t}</option>)}
    </select>
  );
}
