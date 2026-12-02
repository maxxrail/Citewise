# Citewise dashboard

Next.js 16 (App Router) + TypeScript + Tailwind 4 + Recharts. Every page is a Server
Component that reads the Citewise API server side (`API_URL`); writes (approve/reject)
are Server Actions. Types for the API come from its OpenAPI schema.

```powershell
npm install
$env:API_URL="http://localhost:8000"; npm run dev      # http://localhost:3000
npm run gen:api        # after API changes: uv run python ../scripts/export_openapi.py first
npm run typecheck; npm run lint
npm run test:e2e       # Playwright smoke test against BASE_URL (default http://localhost:3000)
```

Environment:

| Variable | Default | Meaning |
|---|---|---|
| `API_URL` | `http://localhost:8000` | Citewise API, reached from the Next.js server |
| `DASHBOARD_PASSWORD` | unset | If set, the login page asks for it; unset = one-click demo |
| `SESSION_SECRET` | demo value | HMAC key for the session cookie (16+ chars; required with a password) |
