# Deploying Citewise

Two parts, both free-tier friendly:

- **API + worker + Postgres on Fly.io.** One Docker image with two process groups (`fly.toml` at the repo root) and Fly Managed Postgres.
- **Dashboard on Vercel.** The Next.js app in `web/`.

The public demo runs in **mock mode and read-only** (`CITEWISE_MODE=mock`, `READONLY=true` in `fly.toml`):
- Every number comes from recorded fixtures.
- No LLM API is ever called, so it can't spend money.
- Approve and reject return "This is a read-only demo."

The first boot seeds the demo workspace (2 brands × 4 weekly scans, about a minute).

Commands below are PowerShell. They were checked against the Fly.io and Vercel docs on 2026-12-02. If a command has changed, the docs links at the end have the current form.

---

## 0. Before you start (5 min)

1. Install the CLIs:
   - Fly: `iwr https://fly.io/install.ps1 -useb | iex`
   - Vercel: `npm i -g vercel`
2. Log in:
   - `fly auth login` (a free account needs a card on file for Managed Postgres)
   - `vercel login`
3. Check the stack works locally first: `docker compose up`, then open <http://localhost:3000>.

## 1. API on Fly.io (15 min)

From the repo root:

```powershell
# 1. Create the app. The name must be globally unique: put it in fly.toml's `app = ...`.
fly apps create citewise-api-<yourname>

# 2. Create a Postgres cluster (the smallest plan is enough for the demo) and note its ID.
fly mpg create --name citewise-db --region iad --plan dev-256
fly mpg list

# 3. Attach it: this sets the DATABASE_URL secret on the app.
fly mpg attach <CLUSTER_ID> -a citewise-api-<yourname>

# 4. A token for the API: the dashboard sends it, nobody else has it.
#    Keep the value: Vercel needs it in step 2.
$token = [Convert]::ToBase64String((1..32 | ForEach-Object { Get-Random -Maximum 256 }))
fly secrets set API_TOKEN=$token -a citewise-api-<yourname>

# 5. Deploy. The release command migrates and seeds the demo (once, about a minute).
fly deploy

# 6. The worker isn't needed for the read-only demo (it runs scheduled scans): stop it.
fly scale count worker=0 -a citewise-api-<yourname>

# 7. Check it.
curl https://citewise-api-<yourname>.fly.dev/health                                  # {"status":"ok","db":"ok"}
curl https://citewise-api-<yourname>.fly.dev/brands                                  # 401 without the token
curl -H "Authorization: Bearer $token" https://citewise-api-<yourname>.fly.dev/brands  # the brands
```

Notes:
- `DATABASE_URL` may come as `postgres://...`. Citewise rewrites any `postgres://` or `postgresql://` URL to the psycopg driver itself (`core/config.py`), so nothing to edit.
- The seed runs in the release command, once per deploy, under a Postgres advisory lock. It writes a "seeded" marker last.
  - A seed that died halfway is rebuilt on the next `fly deploy`.
  - A complete one is left alone.
  - To rebuild the demo on purpose: `fly ssh console -C "citewise demo seed --reset"`.

## 2. Dashboard on Vercel (10 min)

From the **repo root** (Vercel's monorepo guidance is to link from the root, not the subdirectory):

```powershell
vercel link --repo
```

In the Vercel dashboard → the project → Settings → Build and Deployment → **Root Directory**: enter `web`, then save.

Set the environment variables (production):

```powershell
vercel env add API_URL --environment production --value "https://citewise-api-<yourname>.fly.dev" --no-sensitive --yes
vercel env add API_TOKEN --environment production --sensitive        # paste the token from step 1.4
# Optional: protect the dashboard with a password (otherwise "Enter the demo" signs anyone in).
vercel env add DASHBOARD_PASSWORD --environment production --sensitive
vercel env add SESSION_SECRET --environment production --sensitive   # 32+ random chars
```

Deploy:

```powershell
vercel --prod
```

Then put the dashboard's URL into `fly.toml` → `CORS_ORIGINS` and run `fly deploy` again. (Only direct browser calls to the API need it: the dashboard calls the API from its server.)

**After every `fly deploy`, run `fly scale count worker=0 -a <app>` again.** A deploy recreates every process group in `fly.toml`, including the worker.

## 3. Confirm (2 min)

1. Open the Vercel URL, click **Enter the demo**, and check every page in the sidebar shows data.
2. Optional: run the smoke test against it. It *approves* a draft, so on the read-only demo expect it to stop at the approve step with "read-only demo", which is correct.
   ```powershell
   cd web; $env:BASE_URL="https://<your-app>.vercel.app"; npx playwright test -g "every dashboard page"
   ```
3. Write the live URL into `PROGRESS.md` (Module 8 acceptance: "Maxx confirms live URL").

## Running live (your keys, real cost)

The demo deployment stays mock. To run real scans against your own brand:
- Use a **separate** Fly app with `CITEWISE_MODE=live` and `READONLY=false`.
- **Always set `API_TOKEN` there.** A writable live API without it lets anyone who finds the URL start paid scans; the API logs a warning at startup if you forget.
- Set the keys with `fly secrets set ANTHROPIC_API_KEY=...`.
- Use `fly scale count worker=1` for scheduled scans.
- Keep `MAX_COST_USD_PER_RUN` low (it is the per-command spend cap).

## Costs (December 2026, check the pricing pages)

| Piece | Demo setup | Notes |
|---|---|---|
| Fly app machine | about $0 when idle | `auto_stop_machines = "stop"` and `min_machines_running = 0`: it sleeps between visits, and the first request after a sleep takes a few seconds |
| Fly Managed Postgres | smallest plan | the only always-on cost |
| Vercel | Hobby (free) | |
| LLM APIs | $0 | mock mode |

## Docs used

- Fly config: <https://docs.fly.io/reference/configuration>
- Fly Managed Postgres: <https://docs.fly.io/postgres> and <https://docs.fly.io/postgres/create-and-connect>
- Fly secrets: <https://docs.fly.io/flyctl/secrets-set>
- Vercel monorepos and Root Directory: <https://vercel.com/docs/monorepos>, <https://vercel.com/docs/builds/configure-a-build>
- Vercel env CLI: <https://vercel.com/docs/cli/env>
