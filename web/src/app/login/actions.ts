"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { COOKIE, MAX_AGE, passwordMatches, passwordRequired, sign } from "@/lib/session";

export type LoginState = { error?: string };

/** Only same-origin paths. Parsed the way browsers parse it, so "/\evil.com" and
 * "/\t/evil.com" (which browsers turn into //evil.com) can't redirect off-site. */
// Not exported: every export of a "use server" file is a public action endpoint.
function safeNext(next: FormDataEntryValue | null): string {
  if (typeof next !== "string" || !next.startsWith("/")) return "/";
  try {
    const u = new URL(next, "http://citewise.invalid");
    return u.origin === "http://citewise.invalid" ? u.pathname + u.search : "/";
  } catch {
    return "/";
  }
}

export async function login(_: LoginState, form: FormData): Promise<LoginState> {
  if (passwordRequired() && !passwordMatches(String(form.get("password") ?? ""))) {
    return { error: "That password isn't right." };
  }
  const jar = await cookies();
  jar.set(COOKIE, sign("workspace"), {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production" && process.env.INSECURE_COOKIES !== "true",
    maxAge: MAX_AGE,
    path: "/",
  });
  redirect(safeNext(form.get("next")));
}

export async function logout(): Promise<void> {
  (await cookies()).delete(COOKIE);
  redirect("/login");
}
