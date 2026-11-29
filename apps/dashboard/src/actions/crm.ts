"use server";
/** CRM actions (C2, C4). One job: thin server actions for the deal board. */
import { revalidatePath } from "next/cache";
import { guarded } from "../lib/auth/current";
import * as crm from "../lib/services/crm";
import { runMutation } from "../lib/services/outcome";

const fresh = <T,>(o: T): T => (revalidatePath("/crm"), o);

export const moveDeal = async (id: number, stage: string) =>
  fresh(await guarded((a) => runMutation(a, "MOVE_DEAL", String(id), (c) => crm.moveStage(c, id, stage))));
export const setDealValue = async (id: number, amount: number, currency: string) =>
  fresh(await guarded((a) => runMutation(a, "SET_DEAL_VALUE", String(id), (c) => crm.setDeal(c, id, amount, currency))));
export const linkedinDone = async (id: number) =>
  fresh(await guarded((a) => runMutation(a, "LINKEDIN_NOTE_DONE", String(id), (c) => crm.linkedinDone(c, id))));
