/** Sticky frosted navigation. One job: logo, the 6 screens, workspace switcher and Refresh. */
import Link from "next/link";
import { BrandName } from "./BrandLogo";
import { NavLinks } from "./NavLinks";
import { RefreshButton } from "./RefreshButton";
import { ThemeToggle } from "./ThemeToggle";
import { WorkspaceSwitcher } from "./WorkspaceSwitcher";

export const SCREENS = [
  ["/", "Command Center"], ["/inbox", "Replies"], ["/fleet", "Mailboxes"],
  ["/copy", "Copy Studio"], ["/crm", "Pipeline"], ["/records", "Records"],
] as const;

export function TopNav({ tenant, options }: { tenant: string; options: string[] }) {
  return (
    <header className="sticky top-0 z-40 border-b border-line bg-card/85 backdrop-blur-xl">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-2 px-3 py-2">
        <Link href="/" aria-label="IT Code Lab home"><BrandName /></Link>
        <div className="flex items-center gap-2">
          <WorkspaceSwitcher current={tenant} options={options} />
          <RefreshButton />
          <ThemeToggle />
        </div>
      </div>
      <NavLinks screens={SCREENS} />
    </header>
  );
}
