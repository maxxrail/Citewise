import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

import { COOKIE, verify } from "@/lib/session";

/** Optimistic auth check (Next 16 "proxy", formerly middleware): no valid session cookie
 * -> the login page. Runs on the Node.js runtime, so node:crypto is available. */
export function proxy(request: NextRequest) {
  if (verify(request.cookies.get(COOKIE)?.value)) return NextResponse.next();
  const url = new URL("/login", request.url);
  url.searchParams.set("next", request.nextUrl.pathname + request.nextUrl.search);
  return NextResponse.redirect(url);
}

export const config = {
  // Everything except the login page, Next internals, static files and the health check.
  matcher: ["/((?!login|_next/static|_next/image|favicon.ico|healthz).*)"],
};
