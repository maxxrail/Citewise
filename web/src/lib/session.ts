import { createHash, createHmac, timingSafeEqual } from "node:crypto";

/** One-workspace auth, deliberately small (Module 8 spec: "keep it small").
 *
 * - DASHBOARD_PASSWORD unset: demo mode, "Enter the demo" signs you in.
 * - DASHBOARD_PASSWORD set: the login form checks it.
 * The session is an HMAC-signed cookie (SESSION_SECRET); nothing is stored server side.
 * Writes are protected server side as well: every Server Action re-verifies the cookie,
 * the API checks a bearer token (API_TOKEN) the browser never sees, and the public demo's
 * API is read-only (READONLY=true). */

export const COOKIE = "cw_session";
export const MAX_AGE = 60 * 60 * 24 * 7; // a week

function secret(): string {
  const s = process.env.SESSION_SECRET;
  const password = process.env.DASHBOARD_PASSWORD;
  if (password) {
    // With a password the secret is mandatory (the demo fallback is public), and the key
    // includes a hash of the password, so changing the password signs everyone out.
    if (!s || s.length < 16) throw new Error("SESSION_SECRET (16+ chars) is required when DASHBOARD_PASSWORD is set");
    return `${s}:${createHash("sha256").update(password).digest("hex")}`;
  }
  return s && s.length >= 16 ? s : "citewise-demo-session-secret"; // demo mode: nothing to protect
}

export function sign(subject: string, now = Date.now()): string {
  const payload = `${subject}.${Math.floor(now / 1000) + MAX_AGE}`;
  const mac = createHmac("sha256", secret()).update(payload).digest("base64url");
  return `${payload}.${mac}`;
}

export function verify(token: string | undefined, now = Date.now()): boolean {
  if (!token) return false;
  const i = token.lastIndexOf(".");
  if (i < 0) return false;
  const payload = token.slice(0, i);
  const mac = Buffer.from(token.slice(i + 1));
  const expected = Buffer.from(createHmac("sha256", secret()).update(payload).digest("base64url"));
  if (mac.length !== expected.length || !timingSafeEqual(mac, expected)) return false;
  const expires = Number(payload.split(".").pop());
  return Number.isFinite(expires) && expires * 1000 > now;
}

export function passwordRequired(): boolean {
  return Boolean(process.env.DASHBOARD_PASSWORD);
}

export function passwordMatches(given: string): boolean {
  const want = process.env.DASHBOARD_PASSWORD ?? "";
  const a = Buffer.from(given);
  const b = Buffer.from(want);
  return a.length === b.length && timingSafeEqual(a, b);
}
