# Judge calibration

> Human labels from `evals/datasets/human_labels.jsonl`.

- Date: 2026-12-08. Mode: mock. Judge: `claude-haiku-5-5`.
- Labels: 12 (12 matched to a page in the label queue, 0 stale: the page changed since it was labelled).
- *judge* = the LLM judge's raw score. *final* = the judge capped by the deterministic checks (what the pipeline uses). Spearman on 1-5 scores; Cohen's kappa on pass/fail at the rubric's thresholds; *exact* = share of identical pass/fail (overall) or scores.

| criterion | n | Spearman judge | Spearman final | kappa judge | kappa final | exact judge | exact final |
|---|---|---|---|---|---|---|---|
| factuality | 12 | -0.08 | -0.08 | -0.12 | -0.12 | 17% | 17% |
| coverage | 12 | +0.65 | +0.65 | +0.80 | +0.80 | 58% | 58% |
| tone | 12 | +0.83 | +0.83 | +1.00 | +1.00 | 67% | 67% |
| aeo_structure | 12 | +0.39 | +0.64 | +0.06 | +0.02 | 17% | 0% |
| originality | 12 | +0.41 | +0.41 | +0.00 | +0.00 | 42% | 42% |
| overall | 12 | +0.76 | +0.76 | +0.00 | +0.00 | 75% | 75% |

## How to read it

- n/a means undefined: fewer than 3 items, or one rater gave every item the same score (in mock mode the simulated judge gives almost every criterion a 5, so its raw scores carry no ranking information; the caps do the work).
- Kappa above 0.6 is usually read as substantial agreement, 0.4-0.6 moderate. With ~20 items the confidence interval is wide: treat one decimal place as the precision.
- If *final* agrees with the human much better than *judge*, the deterministic checks are carrying the quality bar and the judge prompt needs work (or a stronger model).
