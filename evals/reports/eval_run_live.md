# Eval run

- Date: 2026-12-04. Mode: live. Trace: `98d3d5e0a5e34ec2b24485976588977c`.
- Main metrics are on a 0-100 scale; the CI gate fails a suite that drops more than 2 points below `evals/baselines/baseline.json`.

```
suite      metric                  score   base  delta cases   cost $  gate
---------------------------------------------------------------------------
content    quality                  84.4      -      -    12   3.1983
           first_draft_quality      34.8      -      -
           prompt_contract         100.0      -      -
```

## content

- quality: 84.44
- first_draft_quality: 34.83
- pass_rate: 0.083
- mean_overall: 3.933
- must_mention_recall: 0.979
- guardrail_ok_rate: 1.0
- errors: 0
- cost_per_item: 0.26653
- p50_ms: 110732.5
- p95_ms: 137167.84999999998
- prompt_contract: 100.0
- not passed (11): content-001, content-002, content-003, content-004, content-005, content-006, content-007, content-009, content-010, content-011, content-012
- note: Judge (claude-haiku-5-5) and generator (claude-opus-5-5) are the same model family, so self-preference bias is possible. The deterministic caps bound it (the judge can lower a score, never rescue a draft); set MODEL_JUDGE to another provider's model to remove it.
