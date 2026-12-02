"use client";

import { useActionState } from "react";

import { login, type LoginState } from "./actions";

export function LoginForm({ needsPassword, next }: { needsPassword: boolean; next: string }) {
  const [state, action, pending] = useActionState<LoginState, FormData>(login, {});
  return (
    <form action={action} className="mt-6 space-y-4">
      <input type="hidden" name="next" value={next} />
      {needsPassword && (
        <div>
          <label htmlFor="password" className="block text-sm font-medium">
            Password
          </label>
          <input
            id="password"
            name="password"
            type="password"
            required
            autoComplete="current-password"
            className="mt-1 w-full rounded-md border border-border px-3 py-2 text-sm"
          />
        </div>
      )}
      {state.error && (
        <p role="alert" className="text-sm text-[#b42318]">
          {state.error}
        </p>
      )}
      <button
        type="submit"
        disabled={pending}
        className="w-full rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:opacity-90 disabled:opacity-60"
      >
        {pending ? "Signing in…" : needsPassword ? "Sign in" : "Enter the demo"}
      </button>
    </form>
  );
}
