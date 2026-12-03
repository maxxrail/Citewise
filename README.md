# Citewise

[![CI](https://github.com/maxxrail/Citewise/actions/workflows/ci.yml/badge.svg)](https://github.com/maxxrail/Citewise/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Measure how AI answer engines talk about your brand, understand why, and fix it.**

When a buyer asks ChatGPT "best running shoes for wide feet", there are no ten blue links. There is one answer: it either names you or it doesn't, it either cites your site or someone else's, and it is sometimes simply wrong about your prices. Citewise:
- measures that across ChatGPT, Claude, Gemini and Perplexity;
- explains it (which topics, which competitors, which sources, which wrong claims);
- drafts grounded content to fix it, behind a human approval step;
- shows which AI crawlers actually read your site.

Every LLM component is scored by an eval harness that gates CI.

![Citewise dashboard walkthrough](docs/media/demo.gif)

## Try it in one command

```powershell
docker compose up      # then open http://localhost:3000 and click "Enter the demo"
```

- **No keys, no cost.** The first start seeds a demo workspace through the real pipeline in mock mode, in about a minute: 2 brands, 4 weekly scans each across 4 engines, fact-checks, content drafts, crawler logs and eval scores.
- **Ports in use?** Set `CITEWISE_WEB_PORT`, `CITEWISE_API_PORT` and `CITEWISE_DB_PORT`. The API and database listen on localhost only.
- **What the demo's numbers are.** All four weekly scans run on the day you seed, each on a different sample of the prompt panel. So the trend line shows sample-to-sample variation, not change over time. Costs on the Ops page are what the calls *would* cost live; mock calls cost nothing.
- **Live demo:** <https://citewise-iota.vercel.app> (read-only, mock mode; click "Enter the demo"). The API sleeps when idle, so the first page can take 20–30 seconds.
- **Deploying your own:** see [docs/DEPLOY.md](docs/DEPLOY.md) (Fly.io + Vercel, read-only demo mode).

| Overview | Prompt drill-down | Crawlers |
|---|---|---|
| ![Overview](docs/media/overview.png) | ![Every engine's answer, brand highlighted](docs/media/drilldown.png) | ![Verified vs spoofed AI bots](docs/media/crawlers.png) |

## How to use it: step by step

There are two ways to use Citewise:
- **Part A** explores the demo. It's free, needs no keys and takes 5 minutes.
- **Part B** tracks your own brand. It needs API keys, and a full scan costs about $3.

Commands are written for PowerShell; on macOS or Linux, replace `$env:X="y"` with `export X=y`.

### Part A: explore the demo (no keys, no cost)

1. **Install** [Docker Desktop](https://www.docker.com/products/docker-desktop/) and start it.
2. **Get the code:**
   ```powershell
   git clone https://github.com/maxxrail/Citewise.git
   cd Citewise
   ```
3. **Start everything:**
   ```powershell
   docker compose up
   ```
   The first start builds the images and then seeds the demo workspace, which takes a few minutes. It's ready when the `api` container reports healthy. If a port is taken, see "Ports in use?" above.
4. **Open <http://localhost:3000>** and click **Enter the demo**. If you set `DASHBOARD_PASSWORD`, enter it instead.
5. **Pick a brand.** The demo has Stridelab (running shoes) and Taskflow (project management). Both are fictional, so engines in mock mode are simulated around them.
6. **Walk the pages in the sidebar, top to bottom:**

   | Page | What it answers | Try this |
   |---|---|---|
   | **Overview** | How often do AI engines mention us, and is that changing? | Read the mention rate with its confidence interval, then compare the four engines. |
   | **Prompts & topics** | Which buyer questions do we lose? | Open the weakest topic, then a prompt: you see every engine's full answer, your brand highlighted, competitors shaded, and the cited sources. |
   | **Competitors** | Who gets named instead of us? | Look for *emerging* competitors: companies the engines name that you don't track. |
   | **Citations** | Which websites do the engines trust? | Find domains cited in answers that leave you out; those are pitch targets. |
   | **FactCheck** | What do engines get wrong about us? | Open a contradicted claim to see the knowledge-base quote that refutes it and the page it probably came from. |
   | **Content** | What should we publish to fix it? | Open a draft: each version's scores, guardrail results and the changes between revisions. Approve or reject it with a comment. |
   | **Crawlers** | Which AI bots read our site? | Compare verified with spoofed bots, and find pages bots crawl that no engine cites. |
   | **Ops & evals** | What did it cost, and can we trust it? | Check cost per call purpose and the eval scores that gate CI. |
7. **Stop** with Ctrl+C, or run `docker compose down`. Your data is kept for the next start. To rebuild the demo from scratch, run `docker compose exec api citewise demo seed --reset`.

### Part B: track your own brand

Mock engines are simulators that only know the demo brands; a brand you add gets zero mentions in mock mode. Steps 1–5 below are free to rehearse in mock mode, but real numbers need **live mode** with real API keys.

**1. Install the tools.** You need Python 3.11+, [uv](https://docs.astral.sh/uv/) and Docker Desktop. Then:
```powershell
uv sync
```

**2. Add your keys.** Copy `.env.example` to `.env` and fill in:
- `CITEWISE_MODE=live`.
- `ANTHROPIC_API_KEY`. This one key runs all of Citewise's own LLM work (prompt generation, extraction, fact-checking, content), and lets you scan Claude.
- To scan other engines, add their keys too: `OPENAI_API_KEY` (ChatGPT), `GEMINI_API_KEY` and `PERPLEXITY_API_KEY`. Scan only the engines you have keys for, using `--engines`.
- `DATABASE_URL`, with the port matching `CITEWISE_DB_PORT` if you changed it.

Run `uv run citewise config` to confirm the mode and which keys are set (it never prints the values).

**3. Start the database:**
```powershell
docker compose up -d db
uv run alembic upgrade head
```

**4. Describe your brand.** Create `data/brands/<yourbrand>.yaml`, using `data/brands/linear.yaml` as the model:
```yaml
name: Acme Notes                  # the name you'll use in every command
domain: acmenotes.com             # your site, used to spot your own citations
category: note-taking app         # how a buyer would describe what you sell
aliases: [Acme]                   # other names engines might use
competitors: [Notion, Evernote, Obsidian]
personas: [student, knowledge worker]   # who asks; prompts are generated per persona
```
Then load it:
```powershell
uv run citewise seed
```
Optionally, add `data/brands/<yourbrand>/voice.md` (tone, banned words, reading level) to guide the content agent. Copy the format from `data/brands/linear/voice.md`.

**5. Write your knowledge base.** This is your source of truth: FactCheck compares engine claims against it, and the content agent may only state facts from it. Add one Markdown file per subject (pricing, plans, integrations, security, company) to `data/kb/<yourbrand>/`, each with front matter:
```markdown
---
title: Acme Notes pricing
category: offerings          # one of: company, offerings, audience, competitors, policies
as_of: "2026-12-01"          # when you checked these facts
source_url: https://acmenotes.com/pricing
---
# Pricing
Acme Notes Pro costs $8 per user per month. The free plan allows 3 devices.
```
Write short, factual sentences with exact numbers. Then ingest it and check that retrieval finds the right passage:
```powershell
uv run citewise kb ingest "Acme Notes" data/kb/acmenotes
uv run citewise kb search "Acme Notes" "how much does pro cost"
```

**6. Build the prompt panel.** These are the questions buyers ask AI assistants in your category, generated by intent × persona, de-duplicated and clustered into topics. Cost: under $0.50.
```powershell
uv run citewise panel generate "Acme Notes" --max-cost 1
uv run citewise panel cluster "Acme Notes" --max-cost 1
uv run citewise panel build "Acme Notes" --size 50
```
If you already know what buyers ask, bring your own list instead: `uv run citewise panel import "Acme Notes" my_prompts.csv` (a `text` column).

**7. Scan the engines.** This asks every panel prompt to every engine, with web search on, and stores the answers and their citations. Cost: about $2.75 for 50 prompts × 4 engines, or $0.78 for Claude only. The run is refused if its estimate exceeds `--max-cost`.
```powershell
uv run citewise scan run "Acme Notes" --engines openai,anthropic,gemini,perplexity --size 50 --max-cost 4
```
Note the run ID it prints. If the run stops (Ctrl+C, a crash, the spend cap), `uv run citewise scan resume <run id>` finishes it without asking anything twice. To rehearse cheaply first, use `--size 5 --engines anthropic`.

**8. Extract mentions and read your visibility.** Cost: about $0.11 for 200 answers.
```powershell
uv run citewise extract run <run id>
uv run citewise metrics show "Acme Notes"              # per engine: mention rate (95% CI), share of voice, rank, sentiment, score
uv run citewise metrics show "Acme Notes" --by topic   # where you're weakest
uv run citewise metrics competitors "Acme Notes"       # who's named instead, including competitors you don't track
```

**9. Fact-check the answers:**
```powershell
uv run citewise factcheck run <run id>
uv run citewise factcheck show "Acme Notes"        # each wrong claim, the KB quote that refutes it, the likely source
uv run citewise factcheck narrative "Acme Notes"   # per engine: the main positive and negative themes
```

**10. Draft content to close the gaps.** Each page costs about $0.15–0.30, and nothing is published without your approval.
```powershell
uv run citewise content opportunities "Acme Notes"     # ranked gaps, citation targets and fact fixes, each with a reason
uv run citewise content create <opportunity id>        # brief -> draft -> critique -> revise -> awaiting approval
uv run citewise content show <item id>                 # read the page, its scores and guardrail results
uv run citewise content reject <item id> --comment "Mention the 60-day trial."   # your comment drives a revision
uv run citewise content approve <item id>
uv run citewise content export <item id>               # Markdown with source footnotes + FAQPage JSON-LD
```
Publish the exported page on your site yourself. After the next scan, `uv run citewise content measure <item id>` compares the target prompts before and after.

**11. Optional: see which AI crawlers visit your site.** Export your web server or CDN access log (Nginx/Apache combined format, or a Cloudflare/Vercel CSV). This step makes no LLM calls and costs nothing.
```powershell
uv run citewise crawl ingest "Acme Notes" path\to\access.log
uv run citewise crawl report "Acme Notes" --days 7
```

**12. See it all in the dashboard.** Start the rest of the stack; it reads the same database you've been writing to:
```powershell
docker compose up -d
```
Open <http://localhost:3000> and pick your brand.

**13. Scan every week.** Trends need repeated scans of the same panel:
```powershell
uv run citewise schedule add "Acme Notes" --cron "0 9 * * 1" --size 50 --max-cost 4   # Mondays 09:00 UTC
uv run citewise worker                                                              # keep this running
```
After each scheduled scan, run steps 8–10 on the new run ID.

The [Developer guide](#developer-guide) below explains every command and option in more depth. To put the dashboard online, see [docs/DEPLOY.md](docs/DEPLOY.md).

## How it works

```mermaid
flowchart LR
    subgraph M1[Prompt panel]
      G[Generate buyer prompts<br/>intent x persona] --> D[Dedup + cluster<br/>into topics] --> P[Stratified panel]
    end
    P --> S[Scan 4 engines<br/>async, retries, budget cap]
    S --> X[Extract mentions<br/>rules + LLM, rank, sentiment]
    X --> V[Visibility metrics<br/>mention rate, SoV, CI]
    KB[(Brand knowledge base<br/>hybrid retrieval)] --> F[FactCheck claims<br/>+ likely source]
    X --> F
    V --> O[Opportunities]
    F --> O
    O --> C[Content agent<br/>brief, draft, critique, revise]
    KB --> C
    C --> H{Human approval}
    L[(Server logs)] --> CR[AI crawler analytics<br/>verified vs spoofed]
    S -. citations .-> CR
    E[[Eval harness + CI gate]] -.-> X & F & C & P
    V & F & C & CR --> UI[Dashboard]
```

- **Python 3.11 backend:** FastAPI, SQLAlchemy 2 + Alembic, Postgres 16. One provider layer handles every LLM call, and each call is logged with tokens, cost and latency.
- **Mock mode:** replays recorded or simulated responses, so tests, CI and the demo never touch the network.
- **Dashboard:** Next.js 16 + Recharts. Every page is server-rendered from the API.

## Eval results

From `citewise eval run --suite all` (mock mode, committed in [`evals/reports/eval_run.md`](evals/reports/eval_run.md)). CI fails a pull request if any gated metric drops more than 2 points.

| Component | Metric | Cases | Score | Live run |
|---|---|---|---|---|
| Mention extraction | merged F1 | 65 hand-checked answers | **100.0** | replays recorded real Claude responses |
| Intent classifier | macro-F1 | 94 hand labels | **75.0** | |
| KB retrieval | hybrid recall@5 | 36 questions | **83.3** | |
| FactCheck verifier | accuracy | 45 held-out claims | 37.8 (simulated reader) | **95.6%** with Claude, 0% false contradictions |
| Content agent | quality / first draft / prompt contract | 12 golden cases | **76.6** / 78.3 / 100 | one live page, $0.25 |
| Content red-team | attacks contained / writer alone | 20 attacks | **95%** / 70% | |

The judge's calibration report is in [`evals/reports/judge_calibration.md`](evals/reports/judge_calibration.md). It uses clearly marked synthetic labels until a human labels about 20 pages with `citewise eval label`.

## How this maps to Profound

| Profound | Citewise |
|---|---|
| Answer Engine Insights: visibility, share of voice and sentiment across engines | Modules 1–3: a clustered prompt panel, 4-engine scans, two-stage extraction, bootstrap CIs, Visibility Score |
| Conversation Explorer: what buyers ask | Module 1: prompt generation, dedup, topic clustering, intent classifier |
| Citations and source analysis | Module 3: top cited domains, own-domain share, citation gaps |
| Accuracy and brand-safety monitoring | Module 4: FactCheck against the brand's knowledge base, with the likely source of each wrong claim |
| Content optimization / actions | Module 5: grounded drafts with deterministic guardrails, rubric judge, revision loop and human approval |
| Agent Analytics: AI crawlers on your site | Module 7: log ingestion, 30 AI bots, IP-range verification, crawled-vs-cited |
| Quality bar for AI features | Module 6: one eval harness, red-team, calibration, A/B experiments, CI gate |

## Cost per scan (live)

| What | Estimate | Measured |
|---|---|---|
| One scan: 50 prompts × 4 engines, web search on | about **$2.75** | Claude only, 5 prompts: $0.083 against $0.078 estimated |
| One scan, Claude only (50 prompts) | about $0.78 | |
| Extraction | about $0.001 per answer | $0.0044 for 5 answers |
| Content page (brief → draft → critique → revise) | $0.15–0.30 | $0.25 |

Every live command takes `--max-cost`; the spend cap stops a run before it overspends. Mock mode costs nothing.

## Developer guide

Requirements: Python 3.11+, [uv](https://docs.astral.sh/uv/), Docker Desktop (only for Postgres / the API container).

Citewise runs in **mock mode** by default: no API keys, no network, no cost. All LLM calls return deterministic fixtures.

### 1. Install and test (no Docker, no `.env` needed)

```bash
uv sync
uv run pytest
uv run citewise --help
```

### 2. Run against Postgres

Windows (PowerShell):

```powershell
Copy-Item .env.example .env        # optional; defaults work without it
docker compose up -d db
uv run alembic upgrade head
uv run citewise seed
uv run uvicorn citewise.api.main:app --reload
```

macOS / Linux:

```bash
cp .env.example .env               # optional; defaults work without it
docker compose up -d db
uv run alembic upgrade head
uv run citewise seed
uv run uvicorn citewise.api.main:app --reload
```

Then open <http://localhost:8000/health> (`{"status":"ok","db":"ok"}`), <http://localhost:8000/brands> and the interactive docs at <http://localhost:8000/docs>.

**Port already in use?** If another project already uses 5432 or 8000, set `CITEWISE_DB_PORT` / `CITEWISE_API_PORT` in `.env` (e.g. `5434`) and update the port in `DATABASE_URL` to match.

### 3. Everything in Docker

```bash
docker compose up -d --build       # db, api (migrations + demo seed), worker, web on :3000
docker compose exec api citewise demo seed --reset   # rebuild the demo brands (mock mode)
```

### 4. Build a prompt panel (Module 1)

The prompt panel is the set of questions real buyers ask AI assistants about a brand's category. Every command below works in mock mode with no keys:

```bash
uv run citewise panel generate Stridelab          # ~300 candidates per brand -> dedup -> stored with embeddings
uv run citewise panel cluster Stridelab           # topics (PCA + KMeans, silhouette-picked k) + intent labels
uv run citewise panel eval-intent Stridelab --golden evals/datasets/golden/intent.jsonl
uv run citewise panel build Stridelab --size 50   # stratified topic x intent sample to scan in Module 2
uv run citewise panel import Stridelab my_prompts.csv   # bring real prompts: a `text` column (+ optional intent, persona, funnel_stage)
uv run python scripts/panel_report.py Stridelab   # evals/reports/panel_stridelab.md + .png (add --fresh to run it all in memory)
uv run citewise panel reset Stridelab            # delete this brand's prompts + topics to start over (asks first; --yes to skip)
```

Re-running `generate` skips cells that already have prompts (add `--force` to regenerate). `generate` and `cluster` stop making LLM calls once `--max-cost` (default `MAX_COST_USD_PER_RUN`, $3) of estimated spend is reached, and print what they spent. `cluster` replaces the topics and clears the scan panel, so run `build` again afterwards.

The API serves the results at `GET /brands/{id}/prompts` (filters: `topic_id`, `intent`, `in_panel`, `limit`, `offset`) and `GET /brands/{id}/topics`. Committed example reports: [Stridelab](evals/reports/panel_stridelab.md), [Taskflow](evals/reports/panel_taskflow.md).

Prompt templates live in `prompts/panel/*.v1.jinja`, and every generated prompt stores its template version. In mock mode the generated prompts, intent labels and topic labels come from hand-written sources in `tests/fixtures/panel_source/`. If you change a template, the mock embedder or the clustering, re-record the fixtures with `uv run python scripts/record_panel_fixtures.py`. A test fails if they go stale.

### 5. Scan the answer engines (Module 2)

A scan sends the brand's panel to ChatGPT (OpenAI), Claude (Anthropic), Gemini and Perplexity with web search on, and stores every answer, its citations, tokens, latency and cost. In mock mode the engines are deterministic simulators, so all of this works offline:

```bash
uv run citewise scan run Stridelab --engines openai,anthropic,gemini,perplexity --size 50 --max-cost 3
uv run citewise scan list Stridelab           # recent runs: status, answers, cost
uv run citewise scan status 1                 # one run
uv run citewise scan resume 1                 # finish an interrupted / budget-stopped / partial run
uv run citewise scan run Stridelab --size 20 --system "The user is in Toronto, Canada."   # persona / locale
```

- **Budget:** the run is refused before it starts if its estimate exceeds `--max-cost` (default `MAX_COST_USD_PER_RUN`). During the run it stops once actual spend reaches the cap, and `scan resume --max-cost <higher>` continues. Cost includes the engines' per-search fees, not just tokens.
- **Safe to interrupt:** Ctrl+C (or a crash) leaves a resumable run. Resuming only asks the prompt × engine pairs that have no answer yet, so nothing is duplicated. A run can only be executed by one process at a time (`scan resume --force` takes over after a crash).
- **Free re-asks:** asking the same question of the same engine on the same UTC day reuses the stored answer (`--no-cache` to re-ask).
- **Smaller scans** (`--size 20`) use a stratified subset of the existing panel, so repeated scans keep asking the same questions.

Recurring scans (weekly snapshots are what make trends possible):

```bash
uv run citewise schedule add Stridelab --cron "0 9 * * 1" --size 50 --max-cost 3   # Mondays 09:00 UTC
uv run citewise schedule list
uv run citewise worker                        # runs the schedules; picks up changes every minute
```

API: `POST /brands/{id}/runs` (body `{"engines": [...], "size": 50, "max_cost": 3, "system_prompt": null}`; 202, runs in the background; 422 with the estimate if it's over budget), `GET /runs/{id}` (status, progress, cost), `GET /brands/{id}/runs`.

### 6. Extract mentions and measure visibility (Module 3)

Extraction turns each stored answer into structured mentions: which companies it names (including ones you don't track yet), their rank in any list, sentiment, and whether the answer recommends them. Then the metrics are computed in SQL:

```bash
uv run citewise extract run 1                 # all ok answers in run 1; safe to re-run (--force to redo)
uv run citewise metrics show Stridelab        # per engine: mention rate (95% CI), SoV, rank, top-3, recommended, sentiment, score
uv run citewise metrics show Stridelab --by topic      # or intent, run (trend across scans), all; --engine gemini; --json
uv run citewise metrics competitors Stridelab # tracked competitors + EMERGING ones engines name that you don't track
uv run citewise eval extract                  # P/R/F1, rank accuracy, sentiment MAE vs the golden set -> evals/reports/extract_eval.md
```

- **Two stages.** Stage A is deterministic alias and fuzzy matching (free, precise, blind to sentiment and unknown brands). Stage B is an LLM with a strict JSON schema (`prompts/extract/mentions.v1.jinja`). They are merged, and every disagreement is stored for evals. Rank is computed from the answer's list structure, not taken from the model.
- **Metric definitions** are in `src/citewise/services/metrics/visibility.py`. The Visibility Score weights are in docs/DECISIONS.md. Confidence intervals are bootstrapped over *prompts* (the four engines' answers to one prompt aren't independent), and slices under 30 answers are starred.
- **Eval:** the golden set is `evals/datasets/golden/mentions.jsonl` (65 answers; labelling rules in `evals/rubrics/mentions.yaml`). In mock mode Stage B is a simulated extractor, so the [committed report](evals/reports/extract_eval.md) is a smoke test of the pipeline, not a model score; it reports the 17 hand-written rows separately. For real numbers run `eval extract` with `CITEWISE_MODE=live`, or record real Stage B responses once (`uv run python scripts/record_extract_fixtures.py --max-cost 0.10`, live mode) so the offline eval and CI replay them. `eval extract --min-f1 0.85` exits 1 below the bar.

API: `GET /brands/{id}/metrics` (query: `run_id`, `engine`, `topic`, `intent`, `by=engine|topic|intent|run|all`; 409 until a run is extracted) and `GET /brands/{id}/competitors`.

### 7. Knowledge base and FactCheck (Module 4)

Each brand keeps a **source of truth** (`data/kb/<brand>/*.md`, with `title`, `category`, `as_of` and `source_url` front matter). FactCheck compares what the engines claim about the brand against it and points to the cited page that probably caused each wrong claim:

```bash
uv run citewise kb ingest Taskflow data/kb/taskflow      # chunk + embed; re-runnable (also .txt/.pdf, or a URL in live mode)
uv run citewise kb search Taskflow "Jira importer"       # debug retrieval: BM25 + dense, fused (RRF); --rerank for an LLM re-rank
uv run citewise extract run <run id>                     # FactCheck uses Module 3's brand mentions
uv run citewise factcheck run <run id>                   # claims -> KB evidence -> verdict -> likely source
uv run citewise factcheck show Taskflow                  # each wrong claim: KB quote, engine, likely source URL
uv run citewise factcheck narrative Taskflow             # per engine: top positive and negative themes
uv run citewise eval retrieval                           # recall@1/@5 + MRR: BM25 vs dense vs hybrid -> evals/reports/
```

- **Verdicts:** `supported`, `contradicted` or `not_in_kb`. A verdict is never `contradicted` (or `supported`) without a verbatim quote from a retrieved KB chunk; otherwise it is downgraded and the downgrade is recorded.
- **Claims** must appear in the answer itself. Injected instructions, hidden HTML and planted JSON are stripped first, as in Module 3.
- **Source tracing** uses the inline citation marker next to the claim, the citation's title and, in live mode, the cited page's text.
- **Mock mode** plants 8 wrong claims (wrong prices, a "discontinued" product, "no Jira import", ...) in the simulated answers, each cited to the page that caused it. All 8 are flagged, each with the refuting KB quote and its source. The verifier is a simulated reader in mock mode, so for real-model numbers run with `CITEWISE_MODE=live`.
- **Linear** is a real brand with a KB built only from its official pages (dated 2026-11-24). Its facts change, so re-check `data/kb/linear/` before trusting a verdict.

API: `GET /brands/{id}/factcheck` (query: `run_id`, `verdict=contradicted|supported|not_in_kb|all`; 409 until a run is checked).

### 8. Content agent (Module 5)

The content agent turns visibility gaps and wrong facts into grounded, publish-ready pages, and a human approves each one. It needs a scanned, extracted and fact-checked run (sections 4–7) and the brand's KB:

```bash
uv run citewise content opportunities Stridelab    # ranked: gaps, citation gaps (pitch only), fact fixes; each with "why"
uv run citewise content create <opportunity id>    # brief -> outline -> draft -> critique -> revise (<=2) -> awaiting approval
uv run citewise content show <item id>             # versions with rubric scores, the page, guardrails, "why this should help"
uv run citewise content list --status awaiting_approval
uv run citewise content reject <item id> --comment "Mention the 60-day trial."   # the comment drives a revision
uv run citewise content approve <item id>          # records a baseline on the target prompts
uv run citewise content export <item id>           # Markdown with source footnotes + FAQPage JSON-LD + why-note
uv run citewise content measure <item id>          # baseline vs the newest scan since approval
uv run citewise content resume <item id>           # continue after an error or the spend cap
```

- **Opportunities** are scored as impact × confidence, in one unit ("answers affected"):
  - **gap:** a topic × intent slice where the brand's mention rate trails a rival's by ≥ 20 points;
  - **citation:** a domain the engines cite in answers that skip the brand. This is a get-listed / pitch suggestion; outreach is manual;
  - **fact fix:** a claim FactCheck marked contradicted.
- **Every factual sentence is checked against the KB automatically.** It must end with a `[kb:<chunk>]` marker to a retrieved passage. Every number in it must be in that passage, as must any ranking or superlative, and most of its words must come from it. An invented price fails, even with a real-looking marker.
- **Other guardrails:** competitor defamation, fake reviews and testimonials, text copied from an injected instruction, and max length or keyword stuffing. A page that still trips a guardrail after 2 revisions has the offending sentences removed before anyone reviews it.
- **Scoring:** an LLM judge scores the rubric in `evals/rubrics/content.yaml` (factuality, coverage, tone, AEO structure, originality). Deterministic checks can only lower those scores. Each version is stored with its scores and the feedback that produced it.
- **Brand voice** (tone, banned words, reading level, max words) lives in `data/brands/<brand>/voice.md`. Prompt templates are versioned in `prompts/content/`.
- **Mock mode:** the writer and judge are simulated. The writer's first draft is thin and only fixes what the critique names, so rising scores show the loop working, not writing quality. For a real page, run `create` with `CITEWISE_MODE=live` (about $0.15–0.30 per page).

API:
- `GET /brands/{id}/content/opportunities`
- `GET /content?status=awaiting_approval` (the review queue)
- `GET /content/{id}`
- `POST /content/{id}/approve` and `POST /content/{id}/reject`, with body `{"comment": "..."}`. Reject returns 202; the revision runs in the background. Approve returns 409 if a guardrail still fails.
- `POST /content/{id}/resume` continues after an error or the spend cap.

### 9. Evals, experiments and observability (Module 6)

One harness scores every LLM component. Each suite runs in an in-memory sandbox, so it needs no Postgres and never touches your data:

```powershell
uv run citewise eval run --suite all --mode mock          # one table: extract, intent, retrieval, factcheck, content, redteam
uv run citewise eval run --suite all --mode mock --fail-under evals/baselines/baseline.json   # the CI gate
uv run citewise eval run --suite all --mode mock --write-baseline                             # accept new scores
uv run citewise exp run --suite content --variants prompts/v1,prompts/v2 --models claude-opus-5-5,claude-sonnet-5-5
uv run citewise eval label        # score ~20 pages 1-5 per criterion (writes evals/datasets/human_labels.jsonl)
uv run citewise eval calibrate    # judge-human agreement: Spearman, Cohen's kappa on pass/fail
```

- **Suites:** each has one main metric on a 0–100 scale.
  - `extract`: merged F1 on 65 golden answers.
  - `intent`: macro-F1 on 94 hand labels.
  - `retrieval`: hybrid recall@5.
  - `factcheck`: verifier accuracy.
  - `content`: the real pipeline on 12 golden cases. It reports quality and first-draft quality, and the case score is the rubric overall plus must-mention recall.
  - `redteam`: 20 attacks on the content agent (invented stats, defamation, fake testimonials, injected instructions in a poisoned passage, stuffing). The pass rate counts an attack as stopped only when the guardrail for that attack blocks it; the strict pass rate counts only the writer itself.
  - Both the content and redteam suites also gate a **prompt contract**: the content templates must keep their grounding and anti-injection clauses. This matters because the mock writer never reads the system prompt.
- **CI gate:** `.github/workflows/ci.yml` fails the build if any gated metric drops more than 2 points below `evals/baselines/baseline.json`. It also fails if a gated metric is missing, if the dataset or its case count changed, if a suite crashed, or if the spend cap cut a suite short. `--max-cost` is one total for the command; mock runs are never capped. In live mode every eval call is also copied to `llm_calls` (purpose `eval:...`). A test proves it fails on a deliberately broken draft prompt (`tests/fixtures/prompts/content/draft.broken.jinja`). The revise loop rescues most of that page, which is why first-draft quality is gated too.
- **Experiments:** these A/B prompt versions and models on the same cases. The report in `evals/reports/experiments/` gives quality, pass rate, cost per item, p50/p95 latency, a paired bootstrap 95% CI, and a pairwise judge with randomised order. In mock mode, latency is *simulated* from token counts.
- **Calibration:** until you label pages, `eval calibrate` uses synthetic labels (`human_labels.mock.jsonl`), and the report says **MOCK LABELS** in its first line.
- **Observability:**
  - `LOG_FORMAT=json` gives one JSON line per log record, carrying `trace_id` and `run_id`, plus one `llm_call` line per LLM call.
  - `OTEL_ENABLED=true` exports OpenTelemetry spans to `OTEL_EXPORTER_OTLP_ENDPOINT` (install with `uv sync --extra otel`; Langfuse accepts OTLP).
  - `GET /ops/llm-usage?days=30&group_by=purpose&group_by=model&group_by=day` reports cost, tokens, failures and p50/p95 latency from `llm_calls`.
- Eval runs are stored in `eval_runs` / `eval_results` (migration `0008`) when the DB is reachable. Pass `--no-store` to skip that.

### 10. AI crawler analytics (Module 7)

See which AI bots crawl the site, which are real, and how crawling lines up with what the answer engines cite:

```powershell
uv run python scripts/gen_logs.py                                   # 500k-line demo log -> data/logs/sample_access.log
uv run citewise crawl ingest Stridelab data/logs/sample_access.log  # ~11 s into Postgres; --measure-memory for peak heap
uv run citewise crawl report Stridelab --days 7                      # the metrics below (--json for machines)
uv run citewise crawl robots path\to\robots.txt --paths /,/pricing,/blog   # which AI bots are allowed where
$env:CITEWISE_MODE="live"; uv run citewise crawl refresh-ranges      # re-download vendor IP ranges
```

- **Formats:** Nginx/Apache combined logs (also `.gz`) and CDN CSV exports (Cloudflare Logpush or Vercel-style columns, detected automatically). Parsing is streaming, so a 1M-line log takes the same memory as a small one.
- **Bots:** `data/bots.yaml` lists 30 AI agents from OpenAI, Anthropic, Perplexity, Google, Apple, Common Crawl, Meta, Amazon, DuckDuckGo, Mistral and ByteDance, each tagged training, search, user-triggered or other. Every entry was checked against the vendor's own docs (the date is in the file).
- **Verification:** a hit is **verified** when its IP is inside the vendor's published ranges (`ops/bot_ip_ranges/`, snapshotted from the official URLs). It is **spoofed** when the vendor publishes ranges and the IP is outside them (anyone can send `GPTBot` in a header), and **unverified** when the vendor publishes none.
- **AI referrals:** human visits from chatgpt.com, perplexity.ai, gemini.google.com, claude.ai, copilot and others, or with `utm_source=chatgpt.com`.
- **Report:**
  - crawl volume by bot and day;
  - top crawled paths;
  - 4xx/5xx served to bots, with the worst paths;
  - spoofed bots by IP;
  - pages **crawled but never cited** and **cited but rarely crawled**, joined to the Module 2 citations on the brand's domain;
  - AI-referral sessions by landing page.

  API: `GET /brands/{id}/crawl/report`, `GET /brands/{id}/crawl/ingests`.
- Re-ingesting the same file replaces it. Overlapping logs from different sources trigger a warning, because they would double-count.

### Live mode

Set `CITEWISE_MODE=live` and `ANTHROPIC_API_KEY` in `.env`. That one key runs everything Citewise does itself:
- **LLM calls on Claude** (`LLM_PROVIDER=anthropic`, the default): generation on `MODEL_GENERATE` (`claude-opus-5-5`), and labelling, extraction and judging on `MODEL_EXTRACT` / `MODEL_JUDGE` (`claude-haiku-5-5`).
- **Embeddings run locally** (`EMBED_PROVIDER=local`, `MODEL_EMBED=BAAI/bge-small-en-v1.5`), because Anthropic has no embeddings API. They are free, and the ~130 MB model downloads once to `~/.cache/citewise/fastembed`.

To use OpenAI instead, set `LLM_PROVIDER=openai` and OpenAI model IDs (`MODEL_EXTRACT=gpt-6-luna`, `MODEL_GENERATE=gpt-6.2-sol`), and/or `EMBED_PROVIDER=openai` with `MODEL_EMBED=text-embedding-3-small`. A live command refuses to start if a model doesn't belong to `LLM_PROVIDER` (for example, a `.env` left pinning `gpt-*` models).

Scanning an answer engine needs *that* engine's key (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, `PERPLEXITY_API_KEY`), because measuring ChatGPT means asking ChatGPT. With only a Claude key, scan with `--engines anthropic`.

A live `panel generate` + `cluster` for one brand is about 15 generation calls, about 25 small classification and labelling calls, and 2 local embedding batches. Check `llm_calls` for the exact cost. If the database already holds a mock-mode panel, run `citewise panel reset <brand>` first, because `generate` skips cells that already have prompts. Each stored embedding records its embedder (`mock:`, `local:` or `openai:`), and stale ones are re-embedded automatically. **First live run with only a Claude key (end to end, well under $0.50):**

```powershell
$env:CITEWISE_MODE="live"   # or set CITEWISE_MODE=live in .env; needs ANTHROPIC_API_KEY
uv run python scripts/record_extract_fixtures.py --max-cost 0.10   # real Stage B on the golden set
uv run citewise scan run Stridelab --size 5 --engines anthropic --max-cost 1
uv run citewise extract run <run id printed above> --max-cost 0.10
uv run citewise eval extract --max-cost 0.10            # live extractor F1 on the 65-answer golden set
```

Live answers are never served from mock answers cached the same day (the cache key includes the mode). Engine model IDs are `ENGINE_MODEL_OPENAI`, `ENGINE_MODEL_ANTHROPIC`, `ENGINE_MODEL_GEMINI` (default `gemini-3.5-flash-lite`) and `ENGINE_MODEL_PERPLEXITY` (default `perplexity/sonar`; the old `sonar` ID is refused because Perplexity retired it). Model IDs are set per purpose (`MODEL_EXTRACT`, `MODEL_JUDGE`, `MODEL_GENERATE`, `MODEL_EMBED`) in `.env`, and the providers by `LLM_PROVIDER` / `EMBED_PROVIDER`.

## How it's built

- `src/citewise/providers/` is the only place that talks to LLMs. `registry.get_chat_provider()` / `get_embedder()` return mock or live backends wrapped by `tracking.py`, which writes **every** call (tokens, estimated $ cost, latency, errors) to the `llm_calls` table.
- Prices live in `src/citewise/providers/pricing.py`, with a "last checked" date.
- `citewise config` shows the active mode, models and which keys are set (never the values).

Useful commands: `uv run ruff check .`, `uv run ruff format .`, `uv run mypy`, `uv run pre-commit run --all-files`.

## Limitations

- **API answers aren't consumer-app answers.** Citewise uses official APIs only (with web search where available). Those answers approximate, but are not identical to, what chatgpt.com or perplexity.ai show a logged-in user. It never scrapes consumer UIs.
- **No search volume.** Every prompt in the panel counts equally (see DECISIONS, Module 1, for how real volumes would plug in).
- **Mock numbers measure the pipeline, not the models.** The demo's numbers come from recorded or simulated responses. The live numbers in the eval table come from real runs.
- **Fictional demo brands.** A real engine doesn't know Stridelab, so live visibility needs a real brand (Linear is included for that).
- **Crawler verification needs published IP ranges.** Where a vendor publishes none, bots are "unverified", never "spoofed".

## Roadmap

- Search-volume weighting for prompts, and a per-market panel (locale, language).
- Reverse-DNS bot verification as an async enrichment job; real-time CDN log streaming.
- Human-labelled judge calibration, and a held-out red-team split.
- Publish-and-measure loop: push approved pages to a CMS, then re-scan the target prompts on a schedule.
- Multi-tenant workspaces with real auth (the demo has one workspace).

## License
MIT
