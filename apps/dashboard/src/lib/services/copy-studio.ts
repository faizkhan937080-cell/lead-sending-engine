/** Copy Studio writes (PR #31). One job: save, toggle and delete templates. Every change is linted and audited (kind and ids only, never the text). */
import type { Actor } from "../auth/actor";
import { isKind, lint } from "../copy-lint";
import { runMutation, type Outcome } from "./outcome";

const KEY = /^[a-z][a-z0-9_]{1,30}$/;

export function saveTemplate(actor: Actor, id: number | null, angle: string, kind: string, body: string): Promise<Outcome> {
  const text = String(body ?? "").trim();
  return runMutation(actor, id ? "COPY_TEMPLATE_EDIT" : "COPY_TEMPLATE_ADD", id ? String(id) : angle, async (c) => {
    if (!KEY.test(angle) || !isKind(kind)) return { code: "BAD_INPUT", meta: { kind } };
    if (!lint(text).ok) return { code: "FAILS_L6_CHECK", meta: { kind } };
    if (id) {
      const done = await c.query("UPDATE copy_templates SET body = $2, updated_at = now() WHERE id = $1 RETURNING 1", [id, text]);
      return { code: done.rowCount ? "SAVED" : "NOT_FOUND", meta: { kind } };
    }
    const angleOk = await c.query("SELECT 1 FROM copy_angles WHERE angle_key = $1", [angle]);
    if (!angleOk.rowCount) return { code: "NOT_FOUND", meta: { kind } };
    await c.query("INSERT INTO copy_templates (tenant_id, angle_key, kind, body) VALUES (current_setting('app.current_tenant_id', true), $1, $2, $3)", [angle, kind, text]);
    return { code: "SAVED", meta: { kind } };
  });
}

export function setTemplateEnabled(actor: Actor, id: number, enabled: boolean): Promise<Outcome> {
  return runMutation(actor, "COPY_TEMPLATE_TOGGLE", String(id), async (c) => {
    const done = await c.query("UPDATE copy_templates SET enabled = $2, updated_at = now() WHERE id = $1 RETURNING 1", [id, enabled]);
    return { code: done.rowCount ? (enabled ? "ENABLED" : "DISABLED") : "NOT_FOUND" };
  });
}

export function setAngleEnabled(actor: Actor, angle: string, enabled: boolean): Promise<Outcome> {
  return runMutation(actor, "COPY_ANGLE_TOGGLE", angle, async (c) => {
    const done = await c.query("UPDATE copy_angles SET enabled = $2, updated_at = now() WHERE angle_key = $1 RETURNING 1", [angle, enabled]);
    return { code: done.rowCount ? (enabled ? "ENABLED" : "DISABLED") : "NOT_FOUND" };
  });
}

export function deleteTemplate(actor: Actor, id: number): Promise<Outcome> {
  return runMutation(actor, "COPY_TEMPLATE_DELETE", String(id), async (c) => {
    const done = await c.query("DELETE FROM copy_templates WHERE id = $1 RETURNING 1", [id]);
    return { code: done.rowCount ? "DELETED" : "NOT_FOUND" };
  });
}
