/** Copilot chat store (PR #35). One job: keep the last 50 messages in localStorage (key lse_copilot_chat_v1); safe when storage is blocked. */
export type Turn = { role: "user" | "assistant"; content: string; provider?: string; rated?: number };
export const CHAT_KEY = "lse_copilot_chat_v1";
export const CHAT_CAP = 50;

export function loadChat(): Turn[] {
  try {
    const raw = JSON.parse(window.localStorage.getItem(CHAT_KEY) ?? "[]");
    return Array.isArray(raw) ? raw.filter((t) => t && (t.role === "user" || t.role === "assistant") && typeof t.content === "string").slice(-CHAT_CAP) : [];
  } catch { return []; }
}
export function saveChat(turns: Turn[]): void {
  try { window.localStorage.setItem(CHAT_KEY, JSON.stringify(turns.slice(-CHAT_CAP))); } catch { /* storage full or blocked: chat still works in memory */ }
}
export function clearChat(): void { try { window.localStorage.removeItem(CHAT_KEY); } catch { /* ignore */ } }
