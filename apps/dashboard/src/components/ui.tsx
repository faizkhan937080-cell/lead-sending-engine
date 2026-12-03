/** Small glass building blocks. One job: the same card, stat and chip everywhere. */
import type { ReactNode } from "react";

export function Card({ title, aside, children, className = "" }: { title?: string; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`glass min-w-0 p-4 ${className}`}>
      {(title || aside) && (
        <header className="mb-3 flex flex-wrap items-center justify-between gap-2">
          {title && <h2 className="text-sm font-semibold tracking-tight">{title}</h2>}
          {aside}
        </header>
      )}
      {children}
    </section>
  );
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="glass p-4">
      <div className="text-xs font-medium text-mute">{label}</div>
      <div className="mt-1 text-2xl font-semibold tracking-tight">{value}</div>
      {hint && <div className="mt-0.5 text-xs text-mute">{hint}</div>}
    </div>
  );
}

const TONE = { ok: "chip-ok", warn: "chip-warn", fail: "chip-fail", mute: "chip-mute" } as const;
export function Chip({ tone = "mute", children }: { tone?: keyof typeof TONE; children: ReactNode }) {
  return <span className={`chip ${TONE[tone]}`}>{children}</span>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="py-6 text-center text-sm text-mute">{children}</p>;
}

export function Page({ title, sub, controls, children }: { title: string; sub?: string; controls?: ReactNode; children: ReactNode }) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">{title}</h1>
          {sub && <p className="text-sm text-mute">{sub}</p>}
        </div>
        {controls && <div className="flex flex-wrap items-center gap-2">{controls}</div>}
      </div>
      {children}
    </div>
  );
}

export const when = (v: string | Date | null | undefined): string =>
  v ? new Date(v).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" }) : "never";
