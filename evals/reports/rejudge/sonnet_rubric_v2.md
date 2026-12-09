# Judge calibration

> Human labels from `evals/datasets/human_labels.jsonl`.

- Date: 2026-12-08. Mode: mock. Judge: `claude-sonnet-5-5`.
- Labels: 12 (12 matched to a page in the label queue, 0 stale: the page changed since it was labelled).
- *judge* = the LLM judge's raw score. *final* = the judge capped by the deterministic checks (what the pipeline uses). Spearman on 1-5 scores; Cohen's kappa on pass/fail at the rubric's thresholds; *exact* = share of identical pass/fail (overall) or scores.

| criterion | n | Spearman judge | Spearman final | kappa judge | kappa final | exact judge | exact final |
|---|---|---|---|---|---|---|---|
| factuality | 12 | +0.34 | +0.34 | +0.43 | +0.43 | 42% | 42% |
| coverage | 12 | +0.46 | +0.46 | +0.64 | +0.64 | 42% | 42% |
| tone | 12 | +0.80 | +0.80 | +0.80 | +0.80 | 58% | 58% |
| aeo_structure | 12 | +0.40 | +0.50 | +0.06 | +0.04 | 17% | 8% |
| originality | 12 | +0.26 | +0.26 | +0.00 | +0.00 | 58% | 58% |
| overall | 12 | +0.82 | +0.78 | +0.00 | +0.00 | 75% | 75% |

## How to read it

- n/a means undefined: fewer than 3 items, or one rater gave every item the same score (in mock mode the simulated judge gives almost every criterion a 5, so its raw scores carry no ranking information; the caps do the work).
- Kappa above 0.6 is usually read as substantial agreement, 0.4-0.6 moderate. With ~20 items the confidence interval is wide: treat one decimal place as the precision.
- If *final* agrees with the human much better than *judge*, the deterministic checks are carrying the quality bar and the judge prompt needs work (or a stronger model).
