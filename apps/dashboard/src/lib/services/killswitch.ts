/** Global Kill-Switch (SD7). One job: turn sending OFF. Turning it ON is the owner's decision in Neon, never code. */
import type { Tx } from "../db/tx";
import type { Outcome } from "./outcome";

export async function turnSendingOff(c: Tx): Promise<Outcome> {
  const done = await c.query(
    "UPDATE system_config SET value = 'false', updated_at = now() WHERE key = 'GLOBAL_SEND_ENABLED' AND value <> 'false' RETURNING 1",
  );
  return { code: done.rowCount ? "TURNED_OFF" : "ALREADY_OFF" };
}
