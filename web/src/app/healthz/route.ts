/** Liveness for Docker/Vercel health checks (no auth, no API call). */
export function GET() {
  return Response.json({ status: "ok" });
}
