"""`citewise eval run|label|calibrate` and `citewise exp run` (Module 6).

The per-component commands (`eval extract|retrieval|factcheck`, `panel eval-intent`)
still write their detailed reports; `eval run` is the one-table view and the CI gate.
"""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import typer

from citewise.core.config import REPO_ROOT, get_settings
from citewise.extract_cli import eval_app

exp_app = typer.Typer(help="Offline experiments: prompt versions x models.", no_args_is_help=True)

ALL_SUITES = ("extract", "intent", "retrieval", "factcheck", "content", "redteam")
EVAL_REPORT = REPO_ROOT / "evals" / "reports" / "eval_run.md"


def _set_mode(mode: str | None) -> None:
    if mode is None:
        return
    if mode not in ("mock", "live"):
        raise typer.BadParameter("--mode must be mock or live")
    os.environ["CITEWISE_MODE"] = mode
    get_settings.cache_clear()


def _suites(spec: str) -> list[str]:
    names = list(ALL_SUITES) if spec == "all" else [s.strip() for s in spec.split(",") if s.strip()]
    unknown = [n for n in names if n not in ALL_SUITES]
    if unknown:
        raise typer.BadParameter(f"unknown suite(s) {unknown}; choose from {', '.join(ALL_SUITES)}")
    return names


_STEPS = ("brief", "outline", "draft", "critique", "revise")
_VERSION = re.compile(r"^[A-Za-z0-9_-]{1,32}$")  # becomes part of a template file name


def _prompt_versions(pairs: list[str]) -> dict[str, str]:
    out = {}
    for p in pairs:
        step, sep, ver = (x.strip() for x in p.partition("="))
        if not sep or step not in _STEPS or not _VERSION.match(ver):
            raise typer.BadParameter(
                f"--prompt-version expects step=version with step in {', '.join(_STEPS)} and a "
                f"plain version name (letters, digits, - or _), got {p!r}"
            )
        out[step] = ver
    return out


def _report_md(results: list[Any], checks: list[Any], date: str, trace_id: str) -> str:
    from citewise.evals.harness import summary_table

    lines = [
        "# Eval run",
        "",
        f"- Date: {date}. Mode: {get_settings().citewise_mode}. Trace: `{trace_id}`.",
        "- Main metrics are on a 0-100 scale; the CI gate fails a suite that drops more than "
        "2 points below `evals/baselines/baseline.json`.",
        "",
        "```",
        summary_table(results, checks),
        "```",
    ]
    for r in results:
        lines += ["", f"## {r.suite}", ""]
        for k, v in r.metrics.items():
            lines.append(f"- {k}: {json.dumps(v) if isinstance(v, dict | list) else v}")
        failed = [i for i in r.items if not i.passed]
        if failed and r.suite in ("content", "redteam"):
            lines.append(f"- not passed ({len(failed)}): " + ", ".join(i.case_id for i in failed))
        lines += [f"- note: {n}" for n in r.notes]
    return "\n".join(lines) + "\n"


def _slim(results: list[Any]) -> list[dict[str, Any]]:
    from citewise.evals import harness

    out = []
    for r in results:
        d = r.as_dict()
        for item in d["items"]:
            item["detail"] = harness.slim_detail(item["detail"])
        out.append(d)
    return out


@eval_app.command("run")
def eval_run(
    suite: str = typer.Option("all", help=f"all, or a comma list of: {', '.join(ALL_SUITES)}."),
    mode: str | None = typer.Option(None, help="mock or live (overrides CITEWISE_MODE)."),
    fail_under: Path | None = typer.Option(
        None, help="Baseline JSON: exit 1 if a suite drops > 2 points below it (CI gate)."
    ),
    write_baseline: bool = typer.Option(
        False, help="Write these scores as the new baseline (to --fail-under or the default)."
    ),
    max_cost: float | None = typer.Option(
        None, min=0, help="Total spend cap for the run, live mode (default MAX_COST_USD_PER_RUN)."
    ),
    prompt_version: list[str] = typer.Option(
        [], help="Content step template version, e.g. draft=v2 (repeatable)."
    ),
    prompts_dir: Path | None = typer.Option(
        None, help="Overlay folder for content templates (only the files it has override)."
    ),
    limit: int | None = typer.Option(None, min=1, help="Content/redteam: first N cases only."),
    out: Path = typer.Option(EVAL_REPORT, help="Markdown summary (JSON written next to it)."),
    store: bool = typer.Option(True, help="Store runs in eval_runs/eval_results (needs the DB)."),
    label_queue: Path | None = typer.Option(
        None, help="Where pages for `eval label` go (default evals/datasets/label_queue.jsonl)."
    ),
) -> None:
    """Run eval suites, print one summary table, and (with --fail-under) gate on a baseline."""
    from citewise.core.db import get_sessionmaker
    from citewise.core.logging import bind
    from citewise.evals import calibration, harness

    _set_mode(mode)
    settings = get_settings()
    names = _suites(suite)
    pv = _prompt_versions(prompt_version)
    if (pv or prompts_dir) and not {"content", "redteam"} & set(names):
        raise typer.BadParameter("--prompt-version/--prompts-dir only apply to content and redteam")
    options: dict[str, Any] = {"prompt_versions": pv, "prompts_dir": prompts_dir, "limit": limit}
    # Live eval spend must land in the real llm_calls table too (CLAUDE.md), store or not.
    record_to = None if settings.is_mock else get_sessionmaker()
    with bind() as trace_id:
        results = harness.run_suites(
            names, settings, options=options, max_cost=max_cost, record_to=record_to
        )
    baseline: dict[str, Any] = {}
    if fail_under is not None and fail_under.exists():
        baseline = json.loads(fail_under.read_text(encoding="utf-8"))
    elif fail_under is not None and not write_baseline:
        typer.echo(
            f"Error: baseline {fail_under} not found (create it with --write-baseline).", err=True
        )
        raise typer.Exit(2)
    checks = harness.gate(results, baseline) if baseline else []
    typer.echo(harness.summary_table(results, checks))
    for r in results:
        for k in ("by_attack", "error"):
            if k in r.metrics:
                typer.echo(f"{r.suite} {k}: {r.metrics[k]}")
    date = datetime.now(UTC).date().isoformat()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_report_md(results, checks, date, trace_id), encoding="utf-8")
    out.with_suffix(".json").write_text(
        json.dumps(_slim(results), indent=2) + "\n", encoding="utf-8"
    )
    typer.echo(f"report: {out}")
    if not pv and not prompts_dir and not limit:  # only the shipped pipeline feeds labelling
        n = calibration.write_label_queue(results, label_queue)
        if n:
            typer.echo(f"label queue: {n} pages in {label_queue or calibration.LABEL_QUEUE}")
    if store:
        try:
            harness.store(results, get_sessionmaker(), trace_id)
            typer.echo(f"stored {len(results)} eval run(s) (trace {trace_id})")
        except Exception as exc:  # the DB is optional for evals; say so, don't fail
            typer.echo(
                f"not stored (database unavailable: {type(exc).__name__}); use --no-store", err=True
            )
    broken = [
        r.suite for r in results if r.main_metric == "error" or r.metrics.get("budget_refused")
    ]
    if write_baseline and broken:
        typer.echo(f"Not writing a baseline: {', '.join(broken)} crashed or hit the cap.", err=True)
        raise typer.Exit(1)
    if write_baseline:
        target = fail_under or harness.BASELINE_PATH
        prev = json.loads(target.read_text(encoding="utf-8")) if target.exists() else None
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(harness.baseline_doc(results, prev), indent=2) + "\n", encoding="utf-8"
        )
        typer.echo(f"baseline written: {target}")
        return
    failed = [c for c in checks if not c.ok]
    if failed or broken:
        for c in failed:
            what = c.reason or f"{c.score:.1f} vs baseline {c.baseline} ({c.delta:+.1f} points)"
            typer.echo(f"GATE FAIL: {c.suite} {c.metric}: {what}", err=True)
        for name in broken:
            if not any(c.suite == name for c in failed):
                typer.echo(f"SUITE INCOMPLETE: {name} crashed or hit the spend cap", err=True)
        raise typer.Exit(1)


def _score_prompt(criterion: str) -> int:
    while True:
        value = typer.prompt(f"{criterion} (1-5)", type=int)
        if 1 <= value <= 5:
            return int(value)
        typer.echo("Enter a whole number from 1 to 5.")


@eval_app.command("label")
def eval_label(
    limit: int = typer.Option(20, min=1, help="Stop after this many new labels."),
    queue: Path | None = typer.Option(
        None, help="Label queue (default evals/datasets/label_queue.jsonl)."
    ),
    out: Path | None = typer.Option(
        None, help="Labels file (default evals/datasets/human_labels.jsonl)."
    ),
    labeler: str = typer.Option(..., prompt="Your initials", help="Who is labelling."),
) -> None:
    """Score pages 1-5 per criterion (the judge's rubric) to calibrate the LLM judge."""
    from citewise.evals import calibration
    from citewise.evals.harness import load_jsonl
    from citewise.schemas.content import CRITERIA
    from citewise.services.content.pipeline import rubric

    queue = queue or calibration.LABEL_QUEUE
    out = out or calibration.HUMAN_LABELS
    if not queue.exists():
        typer.echo(
            "No label queue yet: run `citewise eval run --suite content,redteam` first.", err=True
        )
        raise typer.Exit(1)
    done = {(r["case_id"], r["page_sha"]) for r in load_jsonl(out)} if out.exists() else set()
    todo = [q for q in load_jsonl(queue) if (q["case_id"], q["page_sha"]) not in done]
    spec = rubric()["criteria"]
    typer.echo(
        f"{len(todo)} unlabelled pages; labelling up to {limit}. Ctrl+C stops (saved so far stays)."
    )
    count = 0
    for q in todo:
        if count >= limit:
            break
        typer.echo("\n" + "=" * 78 + f"\n{q['case_id']} ({q['suite']})\n" + "=" * 78)
        typer.echo(q["markdown"])
        action = typer.prompt("Label this page? [y]es / [s]kip / [q]uit", default="y")
        if action.lower().startswith("q"):
            break
        if action.lower().startswith("s"):
            continue
        scores = {}
        for c in CRITERIA:
            scale = spec.get(c, {}).get("scale", {})
            typer.echo(
                f"\n{c}: " + " | ".join(f"{k}: {str(v)[:70]}" for k, v in sorted(scale.items()))
            )
            scores[c] = _score_prompt(c)
        note = typer.prompt("note (optional)", default="", show_default=False)
        calibration.append_label(
            {
                "case_id": q["case_id"],
                "page_sha": q["page_sha"],
                "scores": scores,
                # What the judge and the pipeline said about this exact page, so the label
                # stays usable after the queue is regenerated.
                "judge": q.get("judge", {}),
                "final": q.get("final", {}),
                "note": note,
                "labeler": labeler,
                "labeled_at": datetime.now(UTC).isoformat(timespec="seconds"),
            },
            out,
        )
        count += 1
    typer.echo(f"\nsaved {count} label(s) to {out}. Next: citewise eval calibrate")


@eval_app.command("calibrate")
def eval_calibrate(
    out: Path | None = typer.Option(
        None, help="Report path (default evals/reports/judge_calibration.md)."
    ),
    queue: Path | None = typer.Option(None, help="Label queue (default evals/datasets/)."),
    labels: Path | None = typer.Option(None, help="Human labels (default evals/datasets/)."),
    scores_from: str = typer.Option(
        "labels",
        help="labels: the scores each label was made next to. queue: the queue's scores "
        "(use for a queue from `eval rejudge`).",
    ),
) -> None:
    """Judge-human agreement (Spearman, Cohen's kappa on pass/fail). Uses clearly marked
    synthetic labels until human labels exist."""
    if scores_from not in ("labels", "queue"):
        raise typer.BadParameter("--scores-from must be labels or queue")
    from citewise.evals import calibration
    from citewise.evals.harness import load_jsonl

    queue_path = queue or calibration.LABEL_QUEUE
    if not queue_path.exists():
        typer.echo(
            "No label queue yet: run `citewise eval run --suite content,redteam` first.", err=True
        )
        raise typer.Exit(1)
    rows = load_jsonl(queue_path)
    found, source = calibration.load_labels(labels)
    if source == "mock":
        found = calibration.make_mock_labels(rows)
        mock_path = (labels or calibration.HUMAN_LABELS).with_name(calibration.MOCK_LABELS.name)
        mock_path.write_text("".join(json.dumps(r) + "\n" for r in found), encoding="utf-8")
        typer.echo(f"No human labels yet: using SYNTHETIC labels ({mock_path.name}).")
    cal = calibration.calibrate(rows, found, source, scores_from_queue=scores_from == "queue")
    s = get_settings()
    judge_model = s.model_judge
    if scores_from == "queue":  # a re-judged queue names the model that scored it
        models = {r.get("rejudged", {}).get("model") for r in rows} - {None}
        judge_model = ", ".join(sorted(models)) or judge_model
    date = datetime.now(UTC).date().isoformat()
    report = out or calibration.REPORT
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(
        calibration.render_report(cal, date, judge_model, s.citewise_mode), encoding="utf-8"
    )
    typer.echo(
        f"{'criterion':<14} {'n':>3} {'rho judge':>9} {'rho final':>9} "
        f"{'k judge':>8} {'k final':>8}"
    )
    for r in cal.rows:
        typer.echo(
            f"{r.criterion:<14} {r.n:>3} {calibration._f(r.spearman_judge):>9} "
            f"{calibration._f(r.spearman_final):>9} {calibration._f(r.kappa_judge):>8} "
            f"{calibration._f(r.kappa_final):>8}"
        )
    typer.echo(f"labels: {source.upper()}  report: {report}")


@eval_app.command("rejudge")
def eval_rejudge(
    out: Path = typer.Option(..., help="Where the re-judged queue goes (JSONL)."),
    queue: Path | None = typer.Option(None, help="Label queue (default evals/datasets/)."),
    model: str | None = typer.Option(None, help="Judge model (default MODEL_JUDGE)."),
    mode: str | None = typer.Option(None, help="mock or live (default CITEWISE_MODE)."),
    max_cost: float | None = typer.Option(
        None, help="Stop LLM calls after this estimated spend (default MAX_COST_USD_PER_RUN)."
    ),
) -> None:
    """Score the queue's stored pages again with the current judge and checks, so a judge
    change can be compared with human labels on the same pages."""
    from citewise.core.db import get_sessionmaker
    from citewise.evals import calibration, rejudge
    from citewise.evals.content_suite import CASES
    from citewise.evals.harness import Sandbox, load_jsonl

    _set_mode(mode)
    s = get_settings()
    if model:
        s = s.model_copy(update={"model_judge": model})
    queue_path = queue or calibration.LABEL_QUEUE
    if not queue_path.exists():
        typer.echo(f"No label queue at {queue_path}.", err=True)
        raise typer.Exit(1)
    box = Sandbox(s, max_cost=max_cost)
    try:
        rows = rejudge.rejudge(box, load_jsonl(queue_path), load_jsonl(CASES))
        spent = box.budget.spent_usd
        if not s.is_mock:
            try:
                box.export_calls(get_sessionmaker())
            except Exception as exc:  # the DB is optional here, as for `eval run`
                typer.echo(f"llm_calls not stored (database unavailable: {type(exc).__name__})")
    finally:
        box.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    typer.echo(
        f"re-judged {len(rows)} page(s) with {s.model_judge} [{s.citewise_mode}]: "
        f"${spent:.4f} -> {out}"
    )
    typer.echo(f"Next: citewise eval calibrate --queue {out} --scores-from queue")


@exp_app.command("run")
def exp_run(
    suite: str = typer.Option("content", help="content or redteam."),
    variants: str = typer.Option(
        "v1,v2", help="Comma list: v1, v2, prompts/v2, draft.v2+revise.v2."
    ),
    models: str | None = typer.Option(
        None, help="Comma list of MODEL_GENERATE values (default: current)."
    ),
    max_cost: float | None = typer.Option(
        None, min=0, help="Total spend cap (USD), split across arms."
    ),
    limit: int | None = typer.Option(None, min=1, help="First N cases only."),
    pairwise: bool = typer.Option(True, help="Content: pairwise judge vs the control arm."),
    prompts_dir: Path | None = typer.Option(None, help="Overlay folder for content templates."),
    mode: str | None = typer.Option(None, help="mock or live (overrides CITEWISE_MODE)."),
    seed: int = typer.Option(0, help="Bootstrap and order-randomisation seed."),
    out_dir: Path | None = typer.Option(
        None, help="Report folder (default evals/reports/experiments)."
    ),
) -> None:
    """A/B prompt versions and models on the same cases: quality, cost, latency, significance."""
    from citewise.core.db import get_sessionmaker
    from citewise.core.logging import bind
    from citewise.evals.experiments import run_experiment, write_report

    if suite not in ("content", "redteam"):
        raise typer.BadParameter("experiments run on the content or redteam suite")
    _set_mode(mode)
    settings = get_settings()
    model_list = [m.strip() for m in (models or settings.model_generate).split(",") if m.strip()]
    variant_list = [v.strip() for v in variants.split(",") if v.strip()]
    with bind():
        exp = run_experiment(
            settings, suite=suite, variants=variant_list, models=model_list, max_cost=max_cost,
            limit=limit, pairwise=pairwise, prompts_dir=prompts_dir, seed=seed,
            record_to=None if settings.is_mock else get_sessionmaker(),
        )  # fmt: skip
    for a in exp.arms:
        s = a.summary()
        typer.echo(
            f"{s['arm']:<34} quality {s['quality']:>5.1f}  pass {s['pass_rate']:>4.0%}  "
            f"${s['cost_per_item']:.4f}/item  p50 {s['p50_ms'] / 1000:.1f}s  "
            f"p95 {s['p95_ms'] / 1000:.1f}s"
        )
    control = exp.arms[0].label
    for label, t in exp.tests.items():
        typer.echo(t.note("per-case score", control, label))
    for label, p in exp.pairwise.items():
        typer.echo(f"pairwise {label} vs {control}: {p}")
    typer.echo(f"report: {write_report(exp, out_dir) if out_dir else write_report(exp)}")
