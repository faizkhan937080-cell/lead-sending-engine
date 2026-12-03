/** Manual reply templates (PR #32). One job: five ready replies; the sign-off is always the pinned mailbox's first name. */
export const REPLY_TEMPLATES = [
  { id: "call", label: "Book 10-Min Call", text: "Thanks for getting back to me. Would a quick 10 minute call this week suit you? Send me two time slots that work and I will confirm one right away." },
  { id: "audit", label: "Send Quick Audit Notes", text: "Thanks for the reply. I have put together short notes on your site with the three fixes I would make first. I am sending them over in my next message." },
  { id: "pricing", label: "Share Package / Pricing", text: "Happy to share the details. We start with a one time audit and a simple monthly plan after that. Tell me which pages matter most and I will send exact pricing for your case." },
  { id: "later", label: "Follow Up Next Week", text: "No rush at all. I will check back with you early next week." },
  { id: "close", label: "Polite Close / Not Now", text: "Understood, and thank you for letting me know. I will close this thread for now. If the timing changes, just reply here and I will pick it up." },
] as const;

export const firstName = (full: string | null | undefined): string => String(full ?? "").trim().split(/\s+/)[0] || "";
export const signOff = (full: string | null | undefined): string => (firstName(full) ? `Best,\n${firstName(full)}` : "Best");
export const fillTemplate = (id: string, senderFull: string | null | undefined): string => {
  const t = REPLY_TEMPLATES.find((x) => x.id === id);
  return t ? `${t.text}\n\n${signOff(senderFull)}` : "";
};
