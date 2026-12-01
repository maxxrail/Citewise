"""Built-in eval suites. Importing this module registers them in `harness.SUITES`.

extract, retrieval and factcheck wrap the Module 3/4 evaluators (their own commands,
`citewise eval extract|retrieval|factcheck`, still write the detailed reports); intent is
DB-free here; content and redteam run the real content pipeline (`content_suite.py`).
Each main metric is on a 0-100 scale so the CI gate treats every suite the same way.
"""

from __future__ import annotations

from typing import Any

import yaml

from citewise.core.config import REPO_ROOT
from citewise.evals import content_suite  # noqa: F401  (registers content + redteam)
from citewise.evals.harness import ItemResult, Sandbox, SuiteResult, dataset_ref, load_jsonl, suite

GOLDEN = REPO_ROOT / "evals" / "datasets" / "golden"


@suite("extract")
def extract_suite(box: Sandbox, opts: dict[str, Any]) -> SuiteResult:
    from citewise.evals.extract import evaluate, load_brand_configs, load_golden

    s = box.settings
    path = opts.get("dataset") or GOLDEN / "mentions.jsonl"
    report = evaluate(
        load_golden(path),
        load_brand_configs(s.brands_dir),
        box.chat,
        model=s.model_extract,
        mode=s.citewise_mode,
        fixtures_dir=s.fixtures_dir,
        provider=s.llm_provider,
    )
    merged = report.stages["merged"]
    return SuiteResult(
        "extract",
        "merged_f1",
        100 * merged.f1,
        {
            "precision": round(merged.precision, 4),
            "recall": round(merged.recall, 4),
            "f1": round(merged.f1, 4),
            "stage_a_f1": round(report.stages["A"].f1, 4),
            "stage_b_f1": round(report.stages["B"].f1, 4),
            "stage_b_source": report.stage_b_source,
        },
        n_cases=report.rows,
        config={"dataset": dataset_ref(path), "model": s.model_extract},
    )


def _panel_training_set(brand: str) -> tuple[list[str], list[str]]:
    """Teacher labels without a DB: the recorded panel-generation fixtures, labelled by the
    cell they were generated for (or the drift `label` where a careful labeler moved them)."""
    path = REPO_ROOT / "tests" / "fixtures" / "panel_source" / f"{brand.lower()}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    texts, labels = [], []
    for cell in data["cells"]:
        for p in cell["prompts"]:
            texts.append(p["text"])
            labels.append(p.get("label") or cell["intent"])
    return texts, labels


@suite("intent")
def intent_suite(box: Sandbox, opts: dict[str, Any]) -> SuiteResult:
    """Embedding intent classifier, trained per brand on the generated panel (teacher
    labels), scored on the hand-labelled golden set it never saw."""
    from citewise.services.panel.common import as_matrix
    from citewise.services.panel.intent import EmbeddingIntentClassifier, score

    path = opts.get("dataset") or GOLDEN / "intent.jsonl"
    rows = load_jsonl(path)
    gold: list[str] = []
    pred: list[str] = []
    items = []
    for brand in sorted({r["brand"] for r in rows}):
        texts, labels = _panel_training_set(brand)
        x = as_matrix(box.embedder.embed(texts, purpose="panel.embed"))
        clf = EmbeddingIntentClassifier().fit(x, labels)
        brows = [r for r in rows if r["brand"] == brand]
        vec = as_matrix(box.embedder.embed([r["text"] for r in brows], purpose="panel.embed"))
        for r, p in zip(brows, clf.predict_vectors(vec), strict=True):
            p = p or "none"
            gold.append(r["intent"])
            pred.append(p)
            ok = p == r["intent"]
            items.append(
                ItemResult(r["id"], float(ok), ok, detail={"gold": r["intent"], "pred": p})
            )
    a = score(gold, pred)
    return SuiteResult(
        "intent",
        "macro_f1",
        100 * a.macro_f1,
        {"accuracy": round(a.accuracy, 4), "macro_f1": round(a.macro_f1, 4), "labels": a.labels},
        items=items,
        n_cases=a.n,
        config={
            "dataset": dataset_ref(path),
            "classifier": "embedding+logreg",
            "embed": box.settings.model_embed,
        },
    )


@suite("retrieval")
def retrieval_suite(box: Sandbox, opts: dict[str, Any]) -> SuiteResult:
    from citewise.evals.retrieval import evaluate_retrieval

    s = box.settings
    path = opts.get("dataset") or GOLDEN / "kb_qa.jsonl"
    report = evaluate_retrieval(
        load_jsonl(path),
        s.brands_dir.parent / "kb",
        box.embedder,
        mode=s.citewise_mode,
        chunk_tokens=s.kb_chunk_tokens,
        overlap_tokens=s.kb_chunk_overlap,
    )
    summ = {m: sc.summary() for m, sc in report.overall.items()}
    hybrid = summ.get("hybrid") or next(iter(summ.values()))
    return SuiteResult(
        "retrieval",
        "hybrid_recall@5",
        100 * hybrid["recall@5"],
        {m: {k: round(v, 4) for k, v in x.items()} for m, x in summ.items()},
        n_cases=report.rows,
        config={"dataset": dataset_ref(path), "embed": s.model_embed},
    )


@suite("factcheck")
def factcheck_suite(box: Sandbox, opts: dict[str, Any]) -> SuiteResult:
    from citewise.evals.factcheck import evaluate_factcheck

    s = box.settings
    path = opts.get("dataset") or GOLDEN / "factcheck_claims.jsonl"
    report = evaluate_factcheck(
        load_jsonl(path),
        s.brands_dir.parent / "kb",
        box.embedder,
        box.chat,
        model=s.model_judge,
        mode=s.citewise_mode,
        chunk_tokens=s.kb_chunk_tokens,
        overlap_tokens=s.kb_chunk_overlap,
    )
    d = report.as_dict()
    return SuiteResult(
        "factcheck",
        "accuracy",
        100 * float(d["accuracy"]),
        {k: d[k] for k in ("accuracy", "false_contradiction_rate", "evidence_hit_rate")},
        n_cases=report.rows,
        config={"dataset": dataset_ref(path), "model": s.model_judge},
    )
