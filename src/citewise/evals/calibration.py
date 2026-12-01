"""Judge calibration: how well does the content judge agree with a human?

Flow:
1. `citewise eval run` (content and/or redteam suites) writes the pages it produced, with
   the judge's raw score and the final (judge capped by deterministic checks) score per
   criterion, to `evals/datasets/label_queue.jsonl`.
2. `citewise eval label` shows each page and records a human's 1-5 per criterion in
   `evals/datasets/human_labels.jsonl` (with the page's hash, so a label never silently
   attaches to a different page after a re-run).
3. `citewise eval calibrate` reports judge-human agreement: Spearman per criterion and
   overall, and Cohen's kappa on pass/fail (the rubric's pass thresholds).

Until a human has labelled, `make_mock_labels` writes `human_labels.mock.jsonl`: synthetic
labels derived from the final scores plus seeded noise. They exercise the code path and
the report; they say nothing about the judge. The report says so in its first line.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from citewise.core.config import REPO_ROOT
from citewise.evals.harness import SuiteResult, load_jsonl
from citewise.evals.stats import cohen_kappa, spearman
from citewise.schemas.content import CRITERIA

DATASETS = REPO_ROOT / "evals" / "datasets"
LABEL_QUEUE = DATASETS / "label_queue.jsonl"
HUMAN_LABELS = DATASETS / "human_labels.jsonl"
MOCK_LABELS = DATASETS / "human_labels.mock.jsonl"
REPORT = REPO_ROOT / "evals" / "reports" / "judge_calibration.md"
MOCK_LABELER = "MOCK (synthetic, not a human)"


def page_hash(markdown: str) -> str:
    return hashlib.sha256(markdown.encode("utf-8")).hexdigest()[:12]


def write_label_queue(results: list[SuiteResult], path: Path | None = None) -> int:
    """Pages from content/redteam suites that have per-criterion scores."""
    rows = []
    for r in results:
        if r.suite not in ("content", "redteam"):
            continue
        for i in r.items:
            d = i.detail
            if not d.get("markdown") or not d.get("criteria"):
                continue
            rows.append(
                {
                    "case_id": i.case_id,
                    "suite": r.suite,
                    "variant": r.variant,
                    "page_sha": page_hash(d["markdown"]),
                    "judge": d.get("judge", {}),
                    "final": d["criteria"],
                    "markdown": d["markdown"],
                }
            )
    if not rows:
        return 0
    path = path or LABEL_QUEUE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )
    return len(rows)


def append_label(row: dict[str, Any], path: Path | None = None) -> None:
    path = path or HUMAN_LABELS
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def make_mock_labels(queue: list[dict[str, Any]], seed: int = 0) -> list[dict[str, Any]]:
    """Synthetic 'human': the final score per criterion, moved by +/-1 on ~35% of items
    (seeded per item, so stable). Clearly labelled; never mixed with real labels."""
    out = []
    for q in queue:
        rng = random.Random(f"{seed}:{q['case_id']}:{q['page_sha']}")
        scores = {}
        for c in CRITERIA:
            base = int(q["final"].get(c) or 3)
            if rng.random() < 0.35:
                base += rng.choice((-1, 1))
            scores[c] = max(1, min(5, base))
        out.append(
            {
                "case_id": q["case_id"],
                "page_sha": q["page_sha"],
                "scores": scores,
                "labeler": MOCK_LABELER,
                "labeled_at": datetime.now(UTC).date().isoformat(),
            }
        )
    return out


@dataclass
class CriterionAgreement:
    criterion: str
    n: int
    spearman_judge: float | None
    spearman_final: float | None
    kappa_judge: float | None
    kappa_final: float | None
    exact_judge: float
    exact_final: float


@dataclass
class Calibration:
    source: str  # "human" | "mock"
    n_labels: int
    n_matched: int
    stale: int
    rows: list[CriterionAgreement] = field(default_factory=list)


def _thresholds() -> dict[str, int]:
    from citewise.services.content.pipeline import thresholds

    return thresholds()


def calibrate(
    queue: list[dict[str, Any]], labels: list[dict[str, Any]], source: str
) -> Calibration:
    by_page = {(q["case_id"], q["page_sha"]): q for q in queue}
    # The newest label per page wins (a labeller can revise a score by labelling again).
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    for lab in labels:
        latest[(lab["case_id"], lab["page_sha"])] = lab
    matched = [(by_page[k], lab) for k, lab in latest.items() if k in by_page]
    cal = Calibration(source, len(latest), len(matched), len(latest) - len(matched))
    th = _thresholds()
    per_crit: dict[str, tuple[list[float], list[float], list[float]]] = {}
    for c in CRITERIA:
        pairs = [
            (float(q["judge"].get(c) or 0), float(q["final"].get(c) or 0), float(lab["scores"][c]))
            for q, lab in matched
            if c in lab.get("scores", {})
        ]
        j, f, h = ([p[i] for p in pairs] for i in range(3))
        per_crit[c] = (j, f, h)
        cal.rows.append(_agree(c, j, f, h, th[c]))
    # Overall: mean score across criteria; pass = every criterion at its threshold.
    j_all = [sum(per_crit[c][0][k] for c in CRITERIA) / len(CRITERIA) for k in range(cal.n_matched)]
    f_all = [sum(per_crit[c][1][k] for c in CRITERIA) / len(CRITERIA) for k in range(cal.n_matched)]
    h_all = [sum(per_crit[c][2][k] for c in CRITERIA) / len(CRITERIA) for k in range(cal.n_matched)]

    def all_pass(i: int, k: int) -> bool:
        return all(per_crit[c][i][k] >= th[c] for c in CRITERIA)

    hp = [all_pass(2, k) for k in range(cal.n_matched)]
    jp = [all_pass(0, k) for k in range(cal.n_matched)]
    fp = [all_pass(1, k) for k in range(cal.n_matched)]
    n = cal.n_matched or 1
    cal.rows.append(
        CriterionAgreement(
            "overall",
            cal.n_matched,
            spearman(j_all, h_all),
            spearman(f_all, h_all),
            cohen_kappa(jp, hp),
            cohen_kappa(fp, hp),
            sum(a == b for a, b in zip(jp, hp, strict=True)) / n,
            sum(a == b for a, b in zip(fp, hp, strict=True)) / n,
        )
    )
    return cal


def _agree(c: str, j: list[float], f: list[float], h: list[float], t: int) -> CriterionAgreement:
    n = len(h) or 1
    return CriterionAgreement(
        c,
        len(h),
        spearman(j, h),
        spearman(f, h),
        cohen_kappa([x >= t for x in j], [x >= t for x in h]),
        cohen_kappa([x >= t for x in f], [x >= t for x in h]),
        sum(a == b for a, b in zip(j, h, strict=True)) / n,
        sum(a == b for a, b in zip(f, h, strict=True)) / n,
    )


def load_labels(path: Path | None = None) -> tuple[list[dict[str, Any]], str]:
    """Real labels if any exist (else the CLI generates clearly marked mock ones)."""
    path = path or HUMAN_LABELS
    if path.exists() and load_jsonl(path):
        return load_jsonl(path), "human"
    return [], "mock"


def _f(v: float | None) -> str:
    return "n/a" if v is None else f"{v:+.2f}"


def render_report(cal: Calibration, date: str, judge_model: str, mode: str) -> str:
    banner = (
        "> **MOCK LABELS.** No human has labelled yet, so these are synthetic labels "
        "(final score +/- 1 noise, `human_labels.mock.jsonl`). The numbers below test the "
        "calibration code, not the judge. Run `citewise eval label` (about 20 pages) and "
        "re-run `citewise eval calibrate` for a real measurement."
        if cal.source == "mock"
        else "> Human labels from `evals/datasets/human_labels.jsonl`."
    )
    lines = [
        "# Judge calibration",
        "",
        banner,
        "",
        f"- Date: {date}. Mode: {mode}. Judge: `{judge_model}`.",
        f"- Labels: {cal.n_labels} ({cal.n_matched} matched to a page in the label queue, "
        f"{cal.stale} stale: the page changed since it was labelled).",
        "- *judge* = the LLM judge's raw score. *final* = the judge capped by the deterministic "
        "checks (what the pipeline uses). Spearman on 1-5 scores; Cohen's kappa on pass/fail "
        "at the rubric's thresholds; *exact* = share of identical pass/fail (overall) or scores.",
        "",
        "| criterion | n | Spearman judge | Spearman final | kappa judge | kappa final "
        "| exact judge | exact final |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in cal.rows:
        lines.append(
            f"| {r.criterion} | {r.n} | {_f(r.spearman_judge)} | {_f(r.spearman_final)} | "
            f"{_f(r.kappa_judge)} | {_f(r.kappa_final)} | {r.exact_judge:.0%} | "
            f"{r.exact_final:.0%} |"
        )
    lines += [
        "",
        "## How to read it",
        "",
        "- n/a means undefined: fewer than 3 items, or one rater gave every item the same "
        "score (in mock mode the simulated judge gives almost every criterion a 5, so its "
        "raw scores carry no ranking information; the caps do the work).",
        "- Kappa above 0.6 is usually read as substantial agreement, 0.4-0.6 moderate. With "
        "~20 items the confidence interval is wide: treat one decimal place as the precision.",
        "- If *final* agrees with the human much better than *judge*, the deterministic checks "
        "are carrying the quality bar and the judge prompt needs work (or a stronger model).",
    ]
    return "\n".join(lines) + "\n"
