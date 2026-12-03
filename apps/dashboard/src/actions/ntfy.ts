"use server";
/** ntfy test button (PR #27). One job: send one test push, audited, result as a short code. */
import { guarded } from "../lib/auth/current";
import { pushNtfy } from "../lib/ntfy";
import { runMutation } from "../lib/services/outcome";

export const sendTestNotification = async () =>
  guarded((a) => runMutation(a, "NTFY_TEST", null, async () => ({ code: (await pushNtfy("Test notification", "Lead Engine inbox alerts are working.")) ? "PUSH_SENT" : "PUSH_FAILED" })));
