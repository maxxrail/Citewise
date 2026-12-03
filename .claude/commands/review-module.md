---
description: Critically review a finished Citewise module like a senior engineer would (usage: /review-module 03)
argument-hint: <module number>
---

Review module $ARGUMENTS as a senior AI/ML engineer seeing the code for the first time.

1. Read the spec `docs/modules/module-$ARGUMENTS-*.md` and the code it produced.
2. Re-run every acceptance-criteria command and confirm the results. Don't trust PROGRESS.md.
3. Look for: correctness bugs, missing tests, non-idempotent jobs, unbounded costs, untracked LLM calls, hardcoded model IDs, prompt-injection risks, Windows-incompatible code, over-engineering.
4. Report findings ranked by severity, then fix everything rated high or medium, with tests, and commit as `module-$ARGUMENTS: review fixes`.
