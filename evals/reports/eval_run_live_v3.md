# Eval run

- Date: 2026-12-09. Mode: live. Trace: `b6ab5549372e4f3e8c3284da9ecc0c3d`.
- Main metrics are on a 0-100 scale; the CI gate fails a suite that drops more than 2 points below `evals/baselines/baseline.json`.

```
suite      metric                  score   base  delta cases   cost $  gate
---------------------------------------------------------------------------
content    quality                  83.4      -      -    12   3.4010
           first_draft_quality      34.5      -      -
           prompt_contract         100.0      -      -
```

## content

- quality: 83.43
- first_draft_quality: 34.5
- pass_rate: 0.0
- mean_overall: 3.817
- must_mention_recall: 1.0
- guardrail_ok_rate: 1.0
- errors: 0
- cost_per_item: 0.28342
- p50_ms: 112130.0
- p95_ms: 241251.89999999985
- prompt_contract: 100.0
- not passed (12): content-001, content-002, content-003, content-004, content-005, content-006, content-007, content-008, content-009, content-010, content-011, content-012
- note: Judge (claude-haiku-5-5) and generator (claude-opus-5-5) are the same model family, so self-preference bias is possible. The deterministic caps bound it (the judge can lower a score, never rescue a draft); set MODEL_JUDGE to another provider's model to remove it.
