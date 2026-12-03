/** Reply delivery state (PR #30). One job: turn the latest SEND_REPLY command row into Queued / Sending / Sent / Failed. */
export type Delivery = { status: string; result: string | null; created_at_utc: string; finished_at_utc: string | null } | null;
export type DeliveryView = { label: "Queued" | "Sending" | "Sent" | "Failed"; retry: boolean; at: string | null; reason: string };

const REASON: Record<string, string> = {
  NOT_SENT: "The mail server did not accept it.", SENDING_DISABLED: "Sending is switched off.", SUPPRESSED: "This address is suppressed.",
  NO_THREAD: "No original email found to reply to.", BAD_ADDRESS: "A CC or BCC address is not valid.", EMPTY_BODY: "The reply was empty.", NOT_FOUND: "The reply item was not found.",
};

export function deliveryView(d: Delivery): DeliveryView | null {
  if (!d) return null;
  if (d.status === "PENDING") return { label: "Queued", retry: false, at: d.created_at_utc, reason: "" };
  if (d.status === "RUNNING") return { label: "Sending", retry: false, at: d.created_at_utc, reason: "" };
  if (d.status === "DONE" && d.result === "SENT") return { label: "Sent", retry: false, at: d.finished_at_utc, reason: "" };
  return { label: "Failed", retry: true, at: d.finished_at_utc, reason: REASON[d.result ?? ""] ?? "The worker could not send it." };
}
