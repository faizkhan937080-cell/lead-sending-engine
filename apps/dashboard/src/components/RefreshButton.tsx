"use client";
/** Manual Refresh (SD1, SD6). One job: reload the page's data ONCE per click. The dashboard never polls. */
import { useRouter } from "next/navigation";
import { useTransition } from "react";

export function RefreshButton() {
  const router = useRouter();
  const [busy, start] = useTransition();
  return (
    <button className="btn-ghost min-h-[36px] px-3" disabled={busy} onClick={() => start(() => router.refresh())} aria-label="Refresh data">
      {busy ? "Refreshing" : "Refresh"}
    </button>
  );
}
