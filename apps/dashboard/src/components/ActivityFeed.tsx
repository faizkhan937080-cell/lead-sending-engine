/** Live activity feed (PR #31). One job: the last 20 real events (warm-up rounds, rescues, scans, backups, mailbox and copy changes). */
import { Empty, when } from "./ui";

export function ActivityFeed({ feed }: { feed: { at: string; text: string }[] }) {
  if (!feed.length) return <Empty>No activity yet. The next warm-up run writes the first lines.</Empty>;
  return (
    <ul className="max-h-80 space-y-1 overflow-y-auto text-xs">
      {feed.map((e, i) => <li key={i} className="flex gap-2"><span className="shrink-0 text-mute">{when(e.at)}</span><span className="min-w-0 break-words">{e.text}</span></li>)}
    </ul>
  );
}
