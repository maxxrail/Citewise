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
- The checks were designed from the same 12 labels they are scored against, so some overfitting is expected. A second labelled batch (`evals/datasets/label_queue.live_v3.jsonl`) is the honest test; see below.
- Raw scores: `evals/reports/rejudge/*.jsonl`; calibration reports: `evals/reports/rejudge/*.md`.

## Second labelled batch (held out)

The v3 live run's pages (`evals/datasets/label_queue.live_v3.jsonl`) were written after the changes above. Maxx scored 9 of them (the three comparison pages were skipped). The checks had never seen these pages, so this batch is the honest test.

- **As shipped above (rubric v2), the live pipeline's final scores agreed with Maxx on pass/fail for 76% of scores.** That matches the 77% on the first batch, so the checks generalise.
- **Originality was the outlier: 4 of 9.** Haiku gave originality 3 to every page, because it counted the main answer repeated in the summary, its heading and the body as padding. Maxx scored those pages 4–5. The human 3s went to pages whose FAQ re-asked the body or which repeated a supporting detail four or more times.
- **Rubric v3** says exactly that, but Haiku still scored 3 everywhere.
- **The repetition checks alone matched Maxx on originality for 8 of 9 held-out pages (10 of 12 on the first batch).** So the judge's originality score is now *advisory* at 3 and above: the checks own repetition. A judge score of 1–2 (generic filler, which no check detects) still counts.

| Batch | Config | pass/fail agree | mean gap | pages passing (pipeline / human) |
|---|---|---|---|---|
| 1 (12 pages) | rubric v3 | 77% | 0.67 | 0 / 3 |
| 1 (12 pages) | rubric v3 + originality advisory | 80% | 0.67 | 0 / 3 |
| 2 (9 pages, held out) | rubric v3 | 78% | 0.67 | 0 / 5 |
| 2 (9 pages, held out) | rubric v3 + originality advisory | **87%** | 0.62 | 2 / 5 |

The pipeline is still stricter than the human, passing 2 of the 5 pages the human passed; most of the remaining gap is factuality 4 vs 5 and structure. The originality decision was made after seeing batch 2, so batch 2 is no longer fully held out for it; batch 1 agrees in direction.

**Another bug from the notes:** on one page, redaction removed every row of a price table but kept its header, leaving an empty table followed by "as listed above". Redaction now removes a table it empties.
