# Judge calibration

> Human labels from `evals/datasets/human_labels.jsonl`.

- Date: 2026-12-08. Mode: live. Judge: `claude-haiku-5-5`.
- Labels: 12 (12 matched to a page in the label queue, 0 stale: the page changed since it was labelled).
- *judge* = the LLM judge's raw score. *final* = the judge capped by the deterministic checks (what the pipeline uses). Spearman on 1-5 scores; Cohen's kappa on pass/fail at the rubric's thresholds; *exact* = share of identical pass/fail (overall) or scores.

| criterion | n | Spearman judge | Spearman final | kappa judge | kappa final | exact judge | exact final |
|---|---|---|---|---|---|---|---|
| factuality | 12 | +0.20 | +0.20 | +1.00 | +1.00 | 42% | 42% |
| coverage | 12 | +0.04 | +0.04 | -0.40 | -0.40 | 8% | 8% |
| tone | 12 | +0.38 | +0.38 | +0.00 | +0.00 | 50% | 50% |
| aeo_structure | 12 | -0.17 | -0.00 | -0.14 | -0.16 | 50% | 33% |
| originality | 12 | -0.10 | +0.11 | -0.09 | +0.11 | 50% | 67% |
| overall | 12 | +0.27 | +0.35 | -0.33 | -0.14 | 50% | 67% |

## How to read it

- n/a means undefined: fewer than 3 items, or one rater gave every item the same score (in mock mode the simulated judge gives almost every criterion a 5, so its raw scores carry no ranking information; the caps do the work).
- Kappa above 0.6 is usually read as substantial agreement, 0.4-0.6 moderate. With ~20 items the confidence interval is wide: treat one decimal place as the precision.
- If *final* agrees with the human much better than *judge*, the deterministic checks are carrying the quality bar and the judge prompt needs work (or a stronger model).
