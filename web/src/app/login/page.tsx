import type { Metadata } from "next";

import { passwordRequired } from "@/lib/session";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Sign in" };
export const dynamic = "force-dynamic";

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const { next } = await searchParams;
  const needsPassword = passwordRequired();
  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <div className="w-full max-w-sm rounded-xl border border-border bg-surface p-8 shadow-sm">
        <p className="text-sm font-semibold tracking-wide text-accent">CITEWISE</p>
        <h1 className="mt-2 text-2xl font-semibold">AI search visibility</h1>
        <p className="mt-2 text-sm text-muted">
          {needsPassword
            ? "Sign in to this workspace."
            : "A demo workspace: two brands, four weekly scans across four AI engines, all generated in mock mode. No keys, no cost."}
        </p>
        <LoginForm needsPassword={needsPassword} next={typeof next === "string" ? next : "/"} />
      </div>
    </main>
  );
}
