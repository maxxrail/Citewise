"use server";

import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";

import { apiPost } from "@/lib/api";
import { COOKIE, verify } from "@/lib/session";

export type ReviewState = { error?: string; done?: string };

/** Approve or reject a draft. Server Actions are public POST endpoints, so the inputs
 * are validated here; the API enforces the rest (guardrails, state machine, read-only). */
export async function review(_: ReviewState, form: FormData): Promise<ReviewState> {
  // Server Actions are POST endpoints of their own: the page-level proxy check doesn't
  // cover them, so verify the session here too (Next 16 data-security guide).
  if (!verify((await cookies()).get(COOKIE)?.value)) return { error: "Your session expired. Sign in again." };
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
