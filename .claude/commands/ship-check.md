---
description: Pre-launch checklist before sharing Citewise publicly
---

Check that Citewise is ready to share publicly. Report ✅/❌ for each item and fix what you can:

1. Fresh clone test: in a temp folder, clone the repo, `uv sync`, `uv run pytest`, `docker compose up -d` and confirm the dashboard loads demo data with no `.env`.
2. README: pitch, GIF/screenshot, architecture diagram, eval results table with real numbers, "Related tools", quick start, cost per scan, limitations, roadmap.
3. No secrets in git history (`git log -p | grep -iE "sk-|api_key=|AIza"` finds nothing).
4. CI badge green; eval regression gate is active.
5. `docs/WRITEUP.md` exists and uses real numbers from a live scan.
6. Live demo URL in README works and runs in mock/demo mode.
7. Code hygiene: no TODOs left in core paths, no dead modules, ruff clean, type hints on public functions.
8. List the 3 strongest parts of the project to highlight, with file paths.
