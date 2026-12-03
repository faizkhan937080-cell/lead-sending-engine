"use client";
/** Nav pills (PR #36). One job: the 6 screens with a clear active pill. */
import Link from "next/link";
import { usePathname } from "next/navigation";

export function NavLinks({ screens }: { screens: readonly (readonly [string, string])[] }) {
  const path = usePathname() ?? "/";
  return (
    <nav className="mx-auto flex max-w-6xl gap-1 overflow-x-auto px-3 pb-2" aria-label="Screens">
      {screens.map(([href, label]) => {
        const on = href === "/" ? path === "/" : path.startsWith(href);
        return <Link key={href} href={href} aria-current={on ? "page" : undefined} className={`whitespace-nowrap rounded-full px-3.5 py-1.5 text-sm font-medium transition-colors ${on ? "bg-blue text-white shadow-sm" : "text-mute hover:bg-slate-100 hover:text-ink"}`}>{label}</Link>;
      })}
    </nav>
  );
}
