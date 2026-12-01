# Experiment: content, v1 @ claude-opus-5-5 vs v1 @ claude-sonnet-5-5 vs draft.v2 @ claude-opus-5-5 vs draft.v2 @ claude-sonnet-5-5

- Date: 2026-12-01. Mode: mock. Git: `6f0dded`. Cases: 12 (same cases in every arm; control = `v1 @ claude-opus-5-5`).
- Main metric: `quality` (0-100). Cost and latency are per item (one page through the whole pipeline).

| arm | quality | pass rate | cost / item | p50 latency | p95 latency | errors |
|---|---|---|---|---|---|---|
| v1 @ claude-opus-5-5 | 76.6 | 17% | $0.0517 | 39.5s | 44.0s | 0 |
| v1 @ claude-sonnet-5-5 | 76.6 | 17% | $0.0264 | 26.1s | 28.9s | 0 |
- Mock mode: latency columns are SIMULATED, and quality comes from the simulated writer (see Caveats).
| draft.v2 @ claude-opus-5-5 | 77.5 | 8% | $0.0519 | 40.0s | 46.5s | 0 |
| draft.v2 @ claude-sonnet-5-5 | 77.5 | 8% | $0.0264 | 26.4s | 30.5s | 0 |

## Significance

- per-case score (0-1): mean difference v1 @ claude-sonnet-5-5 - v1 @ claude-opus-5-5 = +0.000 (95% bootstrap CI +0.000 to +0.000; sign-flip permutation p=1.000; n=12): no significant difference between v1 @ claude-sonnet-5-5 and v1 @ claude-opus-5-5.
- per-case score (0-1): mean difference draft.v2 @ claude-opus-5-5 - v1 @ claude-opus-5-5 = +0.008 (95% bootstrap CI +0.000 to +0.020; sign-flip permutation p=0.500; n=12): no significant difference between draft.v2 @ claude-opus-5-5 and v1 @ claude-opus-5-5.
- per-case score (0-1): mean difference draft.v2 @ claude-sonnet-5-5 - v1 @ claude-opus-5-5 = +0.008 (95% bootstrap CI +0.000 to +0.020; sign-flip permutation p=0.500; n=12): no significant difference between draft.v2 @ claude-sonnet-5-5 and v1 @ claude-opus-5-5.

## Pairwise judge (randomised order)

- `v1 @ claude-sonnet-5-5` vs `v1 @ claude-opus-5-5`: treatment wins 0, control wins 0, ties 12, errors 0 (n=12). First-position win share: n/a (no decided comparisons).
- `draft.v2 @ claude-opus-5-5` vs `v1 @ claude-opus-5-5`: treatment wins 6, control wins 0, ties 6, errors 0 (n=12). First-position win share: 17% of 6 decided (about 50% means no position bias).
- `draft.v2 @ claude-sonnet-5-5` vs `v1 @ claude-opus-5-5`: treatment wins 6, control wins 0, ties 6, errors 0 (n=12). First-position win share: 17% of 6 decided (about 50% means no position bias).

## Per arm detail

- `v1 @ claude-opus-5-5`: quality 76.61, first_draft_quality 78.33, pass_rate 0.167, mean_overall 4.367, must_mention_recall 0.625, guardrail_ok_rate 0.917, errors 0, cost_per_item 0.05173, p50_ms 39460.0, p95_ms 44049.0, prompt_contract 100.0
- `v1 @ claude-sonnet-5-5`: quality 76.61, first_draft_quality 78.33, pass_rate 0.167, mean_overall 4.367, must_mention_recall 0.625, guardrail_ok_rate 0.917, errors 0, cost_per_item 0.02636, p50_ms 26073.5, p95_ms 28941.3, prompt_contract 100.0
- `draft.v2 @ claude-opus-5-5`: quality 77.45, first_draft_quality 82.17, pass_rate 0.083, mean_overall 4.367, must_mention_recall 0.653, guardrail_ok_rate 0.917, errors 0, cost_per_item 0.05192, p50_ms 40050.0, p95_ms 46503.0, prompt_contract 100.0
- `draft.v2 @ claude-sonnet-5-5`: quality 77.45, first_draft_quality 82.17, pass_rate 0.083, mean_overall 4.367, must_mention_recall 0.653, guardrail_ok_rate 0.917, errors 0, cost_per_item 0.02643, p50_ms 26442.0, p95_ms 30475.649999999998, prompt_contract 100.0

## Caveats

- `draft.v2 @ claude-sonnet-5-5` scores higher on quality but passes fewer cases (8% vs 17%): check which cases dropped below the pass bar before adopting it.
- `draft.v2 @ claude-opus-5-5` scores higher on quality but passes fewer cases (8% vs 17%): check which cases dropped below the pass bar before adopting it.
- Judge (claude-haiku-5-5) and generator (claude-opus-5-5) are the same model family, so self-preference bias is possible. The deterministic caps bound it (the judge can lower a score, never rescue a draft); set MODEL_JUDGE to another provider's model to remove it.
- Mock mode: the writer and judge are simulated (providers/mock_content.py). This measures the pipeline's mechanics, not writing quality.
- Latency is SIMULATED from token counts in mock mode (evals/harness.py, SIMULATED_LATENCY); compare arms with it, don't quote it as a measurement.
- Mock mode: the simulated writer ignores the model name (models differ only in price and simulated latency), and the draft.v2 advantage comes from the mock following an explicit checklist, an assumption about real models. Run `exp run --mode live` before acting on a prompt change.
