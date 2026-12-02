"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { COOKIE, MAX_AGE, passwordMatches, passwordRequired, sign } from "@/lib/session";

export type LoginState = { error?: string };

function safeNext(next: FormDataEntryValue | null): string {
  const n = typeof next === "string" ? next : "/";
  return n.startsWith("/") && !n.startsWith("//") ? n : "/"; // no open redirects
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
