/** ntfy push (PR #27). One job: say if a push target is set, and send one push. Never throws, never exposes the URL. */
const URL_RE = /^https:\/\/[A-Za-z0-9.-]+(:\d+)?\/[A-Za-z0-9_\-./]+$/;
const TOPIC_RE = /^[A-Za-z0-9]{24}$/;
export const INBOX_URL = "https://send.itcodlab.com/inbox";

export function ntfyTarget(env: Record<string, string | undefined> = process.env): string | null {
  const url = (env.NTFY_TOPIC_URL ?? "").trim();
  if (url) return URL_RE.test(url) ? url : null;
  const topic = (env.NTFY_TOPIC ?? "").trim();
  return TOPIC_RE.test(topic) ? `https://ntfy.sh/${topic}` : null;
}

export async function pushNtfy(title: string, message: string, env = process.env, doFetch: typeof fetch = fetch): Promise<boolean> {
  const target = ntfyTarget(env);
  if (!target) return false;
  try {
    const res = await doFetch(target, {
      method: "POST", body: message.slice(0, 500), signal: AbortSignal.timeout(8000),
      headers: { Title: title.slice(0, 80), Priority: "3", Click: INBOX_URL },
    });
    return res.ok;
  } catch {
    return false;
  }
}
