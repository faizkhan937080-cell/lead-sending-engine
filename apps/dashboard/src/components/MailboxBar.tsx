/** Inbox mailbox filter (PR #39, RB2). One job: All / each mailbox with unread counts and an AI ON / Manual pill, plus its own switch. */
import Link from "next/link";
import { AiToggle } from "./AiToggle";
import type { MailboxTab } from "@/lib/queries/inbox-mailboxes";

export function MailboxBar({ boxes, view, current, unreadAll }: { boxes: MailboxTab[]; view: string; current?: number; unreadAll: number }) {
  const tab = (active: boolean) => `inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border px-3 text-sm ${active ? "border-blue bg-blue/10 font-semibold" : "border-line bg-card"}`;
  return (
    <nav className="flex flex-wrap items-center gap-2" aria-label="Mailbox filter">
      <Link className={tab(!current)} href={`/inbox?view=${view}`}>All mailboxes <span className="chip">{unreadAll}</span></Link>
      {boxes.map((b) => (
        <span key={b.id} className="inline-flex items-center gap-1">
          <Link className={tab(current === b.id)} href={`/inbox?view=${view}&mailbox=${b.id}`}>{b.email.split("@")[0]} <span className="chip">{b.unread}</span>
            <span className={`chip ${b.ai === "AI_AUTO" ? "chip-ok" : ""}`}>{b.ai === "AI_AUTO" ? "AI ON" : "Manual"}</span></Link>
          <AiToggle level="MAILBOX" refId={b.id} mode={b.ai} compact />
        </span>
      ))}
    </nav>
  );
}
