"use client";

import { useActionState } from "react";

import { review, type ReviewState } from "./actions";

export function ReviewForm({ itemId, brandId, blocked }: { itemId: number; brandId: number; blocked: string | null }) {
  const [state, action, pending] = useActionState<ReviewState, FormData>(review, {});
  return (
    <form action={action} className="space-y-3">
      <input type="hidden" name="itemId" value={itemId} />
      <input type="hidden" name="brandId" value={brandId} />
      <label htmlFor="comment" className="block text-sm font-medium">
        Comment <span className="font-normal text-muted">(required to reject)</span>
      </label>
      <textarea
        id="comment"
        name="comment"
        rows={3}
        maxLength={2000}
        className="w-full rounded-md border border-border px-3 py-2 text-sm"
        placeholder="e.g. Lead with the 60-day trial."
      />
      {blocked && <p className="text-sm text-[#8a1c1c]">Can&apos;t approve yet: {blocked}</p>}
      <div className="flex gap-2">
        <button
          type="submit"
          name="action"
          value="approve"
          disabled={pending || Boolean(blocked)}
          className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:opacity-90 disabled:opacity-50"
        >
          Approve
        </button>
        <button
          type="submit"
          name="action"
          value="reject"
          disabled={pending}
          className="rounded-md border border-border bg-surface px-4 py-2 text-sm font-medium hover:bg-[#f5f5f5] disabled:opacity-50"
        >
          Reject with comment
        </button>
      </div>
      <p role="status" aria-live="polite" className="text-sm">
        {state.error && <span className="text-[#8a1c1c]">{state.error}</span>}
        {state.done && <span className="text-[#0b5d1a]">{state.done}</span>}
      </p>
    </form>
  );
}
