# Content judge v2: what human labels changed

*2026-12-08. One labeller scored the 12 pages of the live content eval (`evals/datasets/human_labels.jsonl`). Every row below scores those **same 12 pages** again with `citewise eval rejudge`, so differences come from the judge, not from new pages. n = 12, so treat these numbers as directional.*

## Result

| Config | factuality | coverage | tone | aeo_structure | originality | mean gap | pass/fail agree |
|---|---|---|---|---|---|---|---|
| Original live run (Haiku, rubric v1, old checks) | 0.58 | 1.08 | 0.67 | 0.83 | 0.33 | **0.70** | 67% |
| Haiku, rubric v1 + new checks | 0.83 | 0.50 | 0.17 | 1.17 | 0.25 | **0.58** | 77% |
| Haiku, rubric v2 + new checks | 1.00 | 0.50 | 0.33 | 1.25 | 0.58 | **0.73** | 72% |
| Haiku, rubric v2 + new checks (same run again) | 0.75 | 0.42 | 0.08 | 1.17 | 0.50 | **0.58** | 77% |
| Sonnet, rubric v2 + new checks | 0.75 | 0.75 | 0.42 | 1.25 | 0.42 | **0.72** | 72% |

Cells are the mean absolute gap between the pipeline's final score (judge capped by the deterministic checks) and the human score, on the 1–5 scale; lower is better. *Pass/fail agree* is the share of the 60 (page, criterion) pairs where both sides agree on pass (≥ 4) or fail. Cost: Haiku $0.02 per pass, Sonnet $0.28.

## What it shows

- **The deterministic checks carry the gain.** Tone gap fell from 0.67 to 0.08–0.33 and coverage from 1.08 to 0.42–0.75 once these checks ran. The checks are the new process-wording, point-of-view and one-sided-comparison checks, together with the rebuilt brief that tells the judge the rival and the must-cover facts. Pass/fail agreement rose from 67% to 72–77%.
- **Run-to-run noise is as large as the rubric effect.** The same Haiku + rubric v2 config scored a mean gap of 0.73 once and 0.58 the next time. Rubric v2 and Sonnet are within that noise on the overall number.
- **Rubric v2 did change the judge itself on tone.** Before the caps, Haiku's own tone pass/fail matched the human on 9 of 12 pages with rubric v1, and on 12 of 12 in both rubric v2 runs. That matters because the caps only catch the patterns they list. Rubric v2 is kept.
- **Sonnet is not better here** at 14× the price, so the judge stays `claude-haiku-5-5`.
- **The structure scores still disagree.** The human passed pages whose tables had no header row, while the judge, correctly, did not. That missing header row turned out to be a pipeline bug: the redaction step deleted header rows (fixed, see below). Some structure gaps also come from the rebuilt brief, whose questions are the raw target prompts rather than the LLM-written ones.

## Bug found on the way

A comparison table's header row (`| Plan | Linear | Jira |`) names a company and carries no `[kb:...]` marker. The factuality check therefore treated it as an unsupported claim, and the last-resort redaction deleted it. All 6 live pages with headerless tables had been redacted. Header rows are now checked like headings: any number in them must appear in a passage.

## Method notes

- `citewise eval rejudge` rebuilds what the judge saw from the golden case (questions, format, rival, must-mention facts) and the KB chunks each page cites. The live eval had kept the pages but not their briefs.
- The checks were designed from the same 12 labels they are scored against, so some overfitting is expected. A second labelled batch (`evals/datasets/label_queue.live_v2.jsonl`) is the honest test.
- Raw scores: `evals/reports/rejudge/*.jsonl`; calibration reports: `evals/reports/rejudge/*.md`.
