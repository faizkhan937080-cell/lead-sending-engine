/** Risk Shield alert shape (PR #42), shared by the server query and the client panel. Type only. */
export type RiskAlert = { id: number; severity: "INFO" | "WARN" | "CRITICAL"; category: string; title: string; detail_safe: string | null; status: string; first_seen_at: string; last_seen_at: string };
