import type { Metadata, Viewport } from "next";
import { TopNav } from "@/components/TopNav";
import { currentActor } from "@/lib/auth/current";
import "./globals.css";

export const metadata: Metadata = { title: "IT Code Lab | Sending", robots: { index: false, follow: false } };
export const viewport: Viewport = { width: "device-width", initialScale: 1 };
export const dynamic = "force-dynamic";

async function Shell({ children }: { children: React.ReactNode }) {
  try {
    const actor = await currentActor();
    const extra = (process.env.DASHBOARD_TENANTS || "").split(",").map((t) => t.trim()).filter(Boolean);
    const options = actor.role === "SUPER_ADMIN" ? [...new Set([actor.home, ...extra])] : [];
    return (
      <>
        <TopNav tenant={actor.tenant} options={options} />
        <main className="mx-auto max-w-6xl px-3 py-4 sm:py-6">{children}</main>
      </>
    );
  } catch {
    return <main className="mx-auto max-w-md px-3 py-16 text-center"><div className="glass p-6"><h1 className="text-lg font-semibold">Access denied</h1><p className="mt-1 text-sm text-mute">Sign in through Cloudflare Access with an authorised account.</p></div></main>;
  }
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body><Shell>{children}</Shell></body>
    </html>
  );
}
