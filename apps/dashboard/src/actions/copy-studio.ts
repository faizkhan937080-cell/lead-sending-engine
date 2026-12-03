"use server";
/** Copy Studio actions (PR #31). One job: save / toggle / delete templates from the /copy screen. */
import { revalidatePath } from "next/cache";
import { guarded } from "../lib/auth/current";
import { deleteTemplate, saveTemplate, setAngleEnabled, setTemplateEnabled } from "../lib/services/copy-studio";

const done = <T,>(out: T) => { revalidatePath("/copy"); return out; };

export async function saveCopyTemplate(id: number | null, angle: string, kind: string, body: string) {
  return done(await guarded((a) => saveTemplate(a, id ? Number(id) : null, String(angle).slice(0, 40), String(kind).slice(0, 20), String(body).slice(0, 2100))));
}
export async function toggleCopyTemplate(id: number, enabled: boolean) { return done(await guarded((a) => setTemplateEnabled(a, Number(id), Boolean(enabled)))); }
export async function toggleCopyAngle(angle: string, enabled: boolean) { return done(await guarded((a) => setAngleEnabled(a, String(angle).slice(0, 40), Boolean(enabled)))); }
export async function removeCopyTemplate(id: number) { return done(await guarded((a) => deleteTemplate(a, Number(id)))); }
