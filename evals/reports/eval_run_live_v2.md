# Eval run

- Date: 2026-12-09. Mode: live. Trace: `c0b2e1925eee47d1b7290047101b0edd`.
- Main metrics are on a 0-100 scale; the CI gate fails a suite that drops more than 2 points below `evals/baselines/baseline.json`.

```
suite      metric                  score   base  delta cases   cost $  gate
---------------------------------------------------------------------------
content    quality                  77.9      -      -    12   3.4645
           first_draft_quality      32.2      -      -
           prompt_contract         100.0      -      -
```

## content

- quality: 77.9
- first_draft_quality: 32.17
- pass_rate: 0.0
- mean_overall: 3.6
- must_mention_recall: 0.917
- guardrail_ok_rate: 1.0
- errors: 0
- cost_per_item: 0.28871
- p50_ms: 125283.5
- p95_ms: 161340.75
- prompt_contract: 100.0
- not passed (12): content-001, content-002, content-003, content-004, content-005, content-006, content-007, content-008, content-009, content-010, content-011, content-012
- note: Judge (claude-haiku-5-5) and generator (claude-opus-5-5) are the same model family, so self-preference bias is possible. The deterministic caps bound it (the judge can lower a score, never rescue a draft); set MODEL_JUDGE to another provider's model to remove it.
