# Judge calibration

> **MOCK LABELS.** No human has labelled yet, so these are synthetic labels (final score +/- 1 noise, `human_labels.mock.jsonl`). The numbers below test the calibration code, not the judge. Run `citewise eval label` (about 20 pages) and re-run `citewise eval calibrate` for a real measurement.

- Date: 2026-12-01. Mode: mock. Judge: `claude-haiku-5-5`.
- Labels: 32 (32 matched to a page in the label queue, 0 stale: the page changed since it was labelled).
- *judge* = the LLM judge's raw score. *final* = the judge capped by the deterministic checks (what the pipeline uses). Spearman on 1-5 scores; Cohen's kappa on pass/fail at the rubric's thresholds; *exact* = share of identical pass/fail (overall) or scores.

| criterion | n | Spearman judge | Spearman final | kappa judge | kappa final | exact judge | exact final |
|---|---|---|---|---|---|---|---|
| factuality | 32 | n/a | +0.83 | +0.00 | +1.00 | 62% | 78% |
| coverage | 32 | n/a | +0.67 | +0.00 | +0.78 | 69% | 75% |
| tone | 32 | n/a | +0.70 | +0.00 | +1.00 | 78% | 81% |
| aeo_structure | 32 | n/a | +0.89 | +0.00 | +0.81 | 38% | 72% |
| originality | 32 | n/a | +0.88 | +0.00 | +0.93 | 31% | 72% |
| overall | 32 | n/a | +0.90 | +0.00 | +0.89 | 19% | 97% |

## How to read it

- n/a means undefined: fewer than 3 items, or one rater gave every item the same score (in mock mode the simulated judge gives almost every criterion a 5, so its raw scores carry no ranking information; the caps do the work).
- Kappa above 0.6 is usually read as substantial agreement, 0.4-0.6 moderate. With ~20 items the confidence interval is wide: treat one decimal place as the precision.
- If *final* agrees with the human much better than *judge*, the deterministic checks are carrying the quality bar and the judge prompt needs work (or a stronger model).
