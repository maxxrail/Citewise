"""Offline A/B experiments: prompt versions x models on the same cases.

Every arm runs the same suite on the same cases, so the comparison is paired: the
significance test resamples *cases* and looks at per-case score differences (a hard case
is hard for every arm, and pairing removes that variance). The first arm is the control.

Reported per arm: quality (the suite's main metric), pass rate, cost per item and p50/p95
latency per item (simulated in mock mode). For the content suite an optional pairwise
judge compares each arm's page with the control's, in randomised order.
"""

from __future__ import annotations

import itertools
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from citewise.core.config import REPO_ROOT, Settings
from citewise.evals.harness import Sandbox, SuiteResult, git_sha, run_suites
from citewise.evals.pairwise import PairVerdict, compare, summarise
from citewise.evals.stats import PairedBootstrap, paired_bootstrap, percentile

REPORTS = REPO_ROOT / "evals" / "reports" / "experiments"


def parse_variant(spec: str, default_step: str = "draft") -> dict[str, str]:
    """'v2' or 'prompts/v2' -> {'draft': 'v2'}; 'draft.v2+critique.v2' -> both steps;
    'v1' / 'default' -> {} (the shipped templates)."""
    spec = spec.strip().removeprefix("prompts/")
    if spec in ("", "default", "v1"):
        return {}
    out = {}
    for part in spec.split("+"):
        step, _, ver = part.rpartition(".") if "." in part else (default_step, "", part)
        out[step or default_step] = ver
    return out


def variant_label(pv: dict[str, str]) -> str:
    return "+".join(f"{k}.{v}" for k, v in sorted(pv.items())) or "v1"


@dataclass
class Arm:
    label: str
    variant: dict[str, str]
    model: str
    result: SuiteResult

    def scores(self) -> dict[str, float]:
        return {i.case_id: i.score for i in self.result.items}

    def summary(self) -> dict[str, Any]:
        items = self.result.items
        n = len(items) or 1
        lat = [i.latency_ms for i in items if i.error is None]
        return {
            "arm": self.label,
            "quality": round(self.result.score, 2),
            "pass_rate": round(sum(i.passed for i in items) / n, 3),
            "cost_per_item": round(sum(i.cost_usd for i in items) / n, 5),
            "p50_ms": round(percentile(lat, 50)),
            "p95_ms": round(percentile(lat, 95)),
            "errors": sum(i.error is not None for i in items),
            "n": len(items),
        }


@dataclass
class Experiment:
    suite: str
    mode: str
    arms: list[Arm]
    tests: dict[str, PairedBootstrap] = field(default_factory=dict)
    pairwise: dict[str, dict[str, Any]] = field(default_factory=dict)
    verdicts: dict[str, list[PairVerdict]] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def run_experiment(
    settings: Settings,
    *,
    suite: str = "content",
    variants: list[str],
    models: list[str],
    max_cost: float | None = None,
    limit: int | None = None,
    pairwise: bool = False,
    prompts_dir: Path | None = None,
    seed: int = 0,
    record_to: sessionmaker[Session] | None = None,
) -> Experiment:
    """`max_cost` is one total cap (default MAX_COST_USD_PER_RUN) shared by all arms and
    the pairwise judge, in run order; mock mode is never capped."""
    combos = list(itertools.product(variants, models))
    total = settings.max_cost_usd_per_run if max_cost is None else max_cost
    spent = 0.0
    arms = []
    for spec, model in combos:
        pv = parse_variant(spec)
        arm_settings = settings.model_copy(update={"model_generate": model})
        opts: dict[str, Any] = {"prompt_versions": pv, "prompts_dir": prompts_dir}
        if limit:
            opts["limit"] = limit
        [res] = run_suites(
            [suite], arm_settings, options=opts, max_cost=max(0.0, total - spent),
            record_to=record_to,
        )  # fmt: skip
        spent += res.cost_usd
        label = variant_label(pv) + (f" @ {model}" if len(models) > 1 else "")
        arms.append(Arm(label, pv, model, res))
    exp = Experiment(suite, settings.citewise_mode, arms, notes=list(arms[0].result.notes))
    control = arms[0]
    for arm in arms[1:]:
        a, b = control.scores(), arm.scores()
        common = sorted(set(a) & set(b))
        exp.tests[arm.label] = paired_bootstrap(
            [a[c] for c in common], [b[c] for c in common], seed=seed
        )
    if pairwise and suite == "content" and len(arms) > 1:
        box = Sandbox(settings, max_cost=max(0.0, total - spent))
        try:
            for arm in arms[1:]:
                verdicts = _pairwise(box, settings, control, arm, seed)
                exp.verdicts[arm.label] = verdicts
                exp.pairwise[arm.label] = summarise(verdicts)
        finally:
            if record_to is not None and not settings.is_mock:
                box.export_calls(record_to)
            box.close()
    refused = [a.label for a in arms if a.result.metrics.get("budget_refused")]
    if refused:
        exp.notes.insert(0, f"SPEND CAP HIT in {', '.join(refused)}: those arms are incomplete.")
    for arm in arms[1:]:
        ctl, tr = control.summary(), arm.summary()
        if tr["pass_rate"] < ctl["pass_rate"] and tr["quality"] >= ctl["quality"]:
            exp.notes.insert(
                0,
                f"`{arm.label}` scores higher on quality but passes fewer cases "
                f"({tr['pass_rate']:.0%} vs {ctl['pass_rate']:.0%}): check which cases dropped "
                "below the pass bar before adopting it.",
            )
    if settings.is_mock:
        exp.notes.append(
            "Latency is SIMULATED from token counts in mock mode (evals/harness.py, "
            "SIMULATED_LATENCY); compare arms with it, don't quote it as a measurement."
        )
        exp.notes.append(
            "Mock mode: the simulated writer ignores the model name (models differ only in "
            "price and simulated latency), and the draft.v2 advantage comes from the mock "
            "following an explicit checklist, an assumption about real models. Run "
            "`exp run --mode live` before acting on a prompt change."
        )
    return exp


def _pairwise(
    box: Sandbox, settings: Settings, control: Arm, arm: Arm, seed: int
) -> list[PairVerdict]:
    ctl = {i.case_id: i for i in control.result.items}
    out = []
    for item in arm.result.items:
        base = ctl.get(item.case_id)
        if base is None or not item.detail.get("markdown") or not base.detail.get("markdown"):
            continue
        out.append(
            compare(
                box.chat,
                model=settings.model_judge,
                case_id=item.case_id,
                brief={"questions": base.detail.get("questions", [])},
                passages=base.detail.get("passages", []),
                control=base.detail["markdown"],
                treatment=item.detail["markdown"],
                seed=seed,
            )
        )
    return out


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


def render_markdown(exp: Experiment, date: str) -> str:
    control = exp.arms[0]
    lines = [
        f"# Experiment: {exp.suite}, {' vs '.join(a.label for a in exp.arms)}",
        "",
        f"- Date: {date}. Mode: {exp.mode}. Git: `{git_sha() or '?'}`. "
        f"Cases: {control.result.n_cases} (same cases in every arm; control = `{control.label}`).",
        f"- Main metric: `{control.result.main_metric}` (0-100). Cost and latency are per item "
        "(one page through the whole pipeline).",
        *(
            [
                "- Mock mode: latency columns are SIMULATED, and quality comes from the simulated "
                "writer (see Caveats)."
            ]
            if exp.mode == "mock"
            else []
        ),
        "",
        "| arm | quality | pass rate | cost / item | p50 latency | p95 latency | errors |",
        "|---|---|---|---|---|---|---|",
    ]
    for a in exp.arms:
        s = a.summary()
        lines.append(
            f"| {s['arm']} | {s['quality']:.1f} | {s['pass_rate']:.0%} | ${s['cost_per_item']:.4f} "
            f"| {s['p50_ms'] / 1000:.1f}s | {s['p95_ms'] / 1000:.1f}s | {s['errors']} |"
        )
    lines += ["", "## Significance", ""]
    if not exp.tests:
        lines.append("Only one arm: nothing to compare.")
    for label, t in exp.tests.items():
        lines.append("- " + t.note("per-case score (0-1)", control.label, label))
    if exp.pairwise:
        lines += ["", "## Pairwise judge (randomised order)", ""]
        for label, p in exp.pairwise.items():
            lines.append(
                f"- `{label}` vs `{control.label}`: treatment wins {p['treatment_wins']}, "
                f"control wins {p['control_wins']}, ties {p['ties']}, errors {p['errors']} "
                f"(n={p['n']}). First-position win share: "
                + (
                    f"{p['first_position_win_share']:.0%} of {p['decided']} decided "
                    "(about 50% means no position bias)."
                    if p["decided"]
                    else "n/a (no decided comparisons)."
                )
            )
    lines += ["", "## Per arm detail", ""]
    for a in exp.arms:
        m = {k: v for k, v in a.result.metrics.items() if not isinstance(v, dict)}
        lines.append(f"- `{a.label}`: " + ", ".join(f"{k} {v}" for k, v in m.items()))
    if exp.notes:
        lines += ["", "## Caveats", ""] + [f"- {n}" for n in exp.notes]
    return "\n".join(lines) + "\n"


def write_report(exp: Experiment, out_dir: Path = REPORTS) -> Path:
    date = datetime.now(UTC).date().isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{date}-{exp.suite}-{_slug('-vs-'.join(a.label for a in exp.arms))}.md"
    path.write_text(render_markdown(exp, date), encoding="utf-8")
    data = {
        "suite": exp.suite,
        "mode": exp.mode,
        "arms": [a.summary() | {"per_case": a.scores()} for a in exp.arms],
        "tests": {k: vars(v) for k, v in exp.tests.items()},
        "pairwise": exp.pairwise,
        "notes": exp.notes,
    }
    path.with_suffix(".json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path
