"use server";

import { revalidatePath } from "next/cache";

import { apiPost } from "@/lib/api";

export type ReviewState = { error?: string; done?: string };

/** Approve or reject a draft. Server Actions are public POST endpoints, so the inputs
 * are validated here; the API enforces the rest (guardrails, state machine, read-only). */
export async function review(_: ReviewState, form: FormData): Promise<ReviewState> {
  const itemId = Number(form.get("itemId"));
  const brandId = Number(form.get("brandId"));
  const action = form.get("action");
  const comment = String(form.get("comment") ?? "").slice(0, 2000);
  if (!Number.isInteger(itemId) || !Number.isInteger(brandId) || (action !== "approve" && action !== "reject")) {
    return { error: "Invalid request." };
  }
  if (action === "reject" && !comment.trim()) {
    return { error: "Say what to change: the comment becomes the next revision's instructions." };
  }
  const res = await apiPost(`/content/${itemId}/${action}`, { comment });
  if (!res.ok) return { error: res.message };
  revalidatePath(`/b/${brandId}/content`);
  revalidatePath(`/b/${brandId}/content/${itemId}`);
  return { done: action === "approve" ? "Approved." : "Sent back for revision with your comment." };
}
