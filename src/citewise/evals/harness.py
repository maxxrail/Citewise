"""One eval harness for every LLM component (Module 6).

Vocabulary:
- Dataset: a JSONL file of cases (`load_jsonl`), golden sets in `evals/datasets/golden/`.
- Task: the component under test (an extractor, a classifier, the content pipeline).
- Scorer: turns one task output into a 0-1 case score (deterministic, or an LLM judge
  capped by deterministic checks, as the content pipeline does).
- Suite: dataset + task + scorer, with one main metric on a 0-100 scale so the CI gate
  can compare every suite the same way ("dropped more than 2 points").
- EvalRun: one suite's result, stored in `eval_runs` / `eval_results`.

Every suite runs against a `Sandbox`: an in-memory SQLite DB holding the brands and their
KBs, with the normal tracked providers pointed at it. So an eval never needs Postgres, the
cost/latency of each case comes from the same `llm_calls` bookkeeping production uses,
and nothing an eval writes can touch real data.
"""

from __future__ import annotations

import hashlib
import json
import logging
import subprocess
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from citewise.core.config import REPO_ROOT, Settings
from citewise.core.db import Base
from citewise.models.llm_call import LLMCall
from citewise.providers import get_chat_provider, get_embedder
from citewise.providers.base import ChatProvider, EmbeddingProvider
from citewise.providers.budget import BudgetedChatProvider

log = logging.getLogger(__name__)

GATE_TOLERANCE = 2.0  # points on the 0-100 scale (the spec's "drops > 2 points")
BASELINE_PATH = REPO_ROOT / "evals" / "baselines" / "baseline.json"

# Mock calls return instantly, so latency in mock mode is *modelled*, not measured:
# time-to-first-token plus output tokens at a typical decode speed. Rough public figures
# for each tier (not benchmarks); reports label the numbers "simulated".
SIMULATED_LATENCY = {  # model prefix -> (first-token ms, output tokens per second)
    "claude-haiku": (450, 140.0),
    "claude-sonnet": (700, 80.0),
    "claude-opus": (1100, 50.0),
    "claude-fable": (1300, 45.0),
    "gpt-": (600, 90.0),
}
_DEFAULT_LATENCY = (800, 70.0)


def simulated_latency_ms(model: str, tokens_out: int) -> int:
    ttft, tps = next(
        (v for prefix, v in SIMULATED_LATENCY.items() if model.startswith(prefix)),
        _DEFAULT_LATENCY,
    )
    return int(ttft + 1000 * tokens_out / tps)


# ---------------------------------------------------------------- results


@dataclass
class ItemResult:
    case_id: str
    score: float  # 0-1
    passed: bool
    cost_usd: float = 0.0
    latency_ms: int = 0
    detail: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


@dataclass
class SuiteResult:
    suite: str
    main_metric: str
    score: float  # main metric, 0-100
    metrics: dict[str, Any]
    items: list[ItemResult] = field(default_factory=list)
    n_cases: int = 0
    cost_usd: float = 0.0
    variant: str = "default"
    config: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    # Extra metrics the CI gate also checks (0-100), e.g. the content drafter on its own:
    # the revise loop can rescue a broken draft prompt, hiding it from final quality.
    gated: dict[str, float] = field(default_factory=dict)

    def all_gated(self) -> dict[str, float]:
        return {self.main_metric: self.score, **self.gated}

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{i}: invalid JSON ({exc})") from exc
    return rows


def dataset_ref(path: Path) -> dict[str, Any]:
    """Path + content hash, stored with each run so a score names exactly what it scored."""
    # CRLF-normalised: a Windows checkout without eol=lf must not look like a new dataset.
    data = path.read_bytes().replace(b"\r\n", b"\n") if path.exists() else b""
    rel = path.relative_to(REPO_ROOT) if path.is_relative_to(REPO_ROOT) else path
    return {"path": rel.as_posix(), "sha256": hashlib.sha256(data).hexdigest()[:12]}


def git_sha() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


# ---------------------------------------------------------------- sandbox


class Sandbox:
    """In-memory DB + tracked providers for one eval run. Brands and KBs are loaded on
    demand (`ensure_brands`, `ensure_kb`) so suites that don't need them stay fast."""

    def __init__(self, settings: Settings, *, max_cost: float | None = None) -> None:
        self.settings = settings
        self.engine = create_engine(
            "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
        )
        Base.metadata.create_all(self.engine)
        self.factory: sessionmaker[Session] = sessionmaker(bind=self.engine, expire_on_commit=False)
        tracked = get_chat_provider(settings=settings, session_factory=self.factory)
        # Mock calls cost nothing real (their "cost" is the live estimate), so no cap: a
        # local MAX_COST_USD_PER_RUN must not make mock scores depend on the budget.
        default = settings.max_cost_usd_per_run if max_cost is None else max_cost
        cap = float("inf") if settings.is_mock else default
        self.budget = BudgetedChatProvider(tracked, cap)
        self.chat: ChatProvider = self.budget
        self.embedder: EmbeddingProvider = get_embedder(
            settings=settings, session_factory=self.factory
        )
        self._brands = False
        self._kb: set[str] = set()

    def close(self) -> None:
        self.engine.dispose()

    def export_calls(self, target: sessionmaker[Session]) -> int:
        """Copy this sandbox's llm_calls rows into the app DB (live mode), purpose-prefixed
        `eval:`, so real eval spend shows in `llm_calls` and `/ops/llm-usage`."""
        with self.factory() as s:
            rows = s.scalars(select(LLMCall).order_by(LLMCall.id)).all()
        copies = [
            LLMCall(
                created_at=r.created_at,
                purpose=f"eval:{r.purpose}"[:64],
                run_id=None,
                kind=r.kind,
                provider=r.provider,
                model=r.model,
                tokens_in=r.tokens_in,
                tokens_out=r.tokens_out,
                cost_usd=r.cost_usd,
                latency_ms=r.latency_ms,
                ok=r.ok,
                error=r.error,
            )
            for r in rows
        ]
        with target() as t:
            t.add_all(copies)
            t.commit()
        return len(copies)

    def ensure_brands(self) -> None:
        if self._brands:
            return
        from citewise.services.brands import seed_brands

        with self.factory() as s:
            seed_brands(s, self.settings.brands_dir)
            s.commit()
        self._brands = True

    def ensure_kb(self, brand: str) -> None:
        if brand.casefold() in self._kb:
            return
        from citewise.services.kb.ingest import collect_docs, ingest
        from citewise.services.panel.common import resolve_brand

        self.ensure_brands()
        kb_dir = self.settings.brands_dir.parent / "kb" / brand.lower()
        docs = collect_docs(str(kb_dir), None, live=False)
        with self.factory() as s:
            ingest(
                s,
                resolve_brand(s, brand),
                docs,
                self.embedder,
                chunk_tokens=self.settings.kb_chunk_tokens,
                overlap_tokens=self.settings.kb_chunk_overlap,
            )
            s.commit()
        self._kb.add(brand.casefold())

    def last_call_id(self) -> int:
        with self.factory() as s:
            return int(s.scalar(select(func.coalesce(func.max(LLMCall.id), 0))) or 0)

    def calls_since(self, call_id: int) -> tuple[float, int, int]:
        """(cost, latency ms, calls) of chat calls after `call_id`. Latency is summed,
        because a case's steps run one after another; mock latency is simulated."""
        with self.factory() as s:
            rows = s.scalars(
                select(LLMCall).where(LLMCall.id > call_id, LLMCall.kind == "chat")
            ).all()
        cost = sum(r.cost_usd for r in rows)
        if self.settings.is_mock:
            latency = sum(simulated_latency_ms(r.model, r.tokens_out) for r in rows)
        else:
            latency = sum(r.latency_ms for r in rows)
        return cost, latency, len(rows)

    @contextmanager
    def metered(self) -> Iterator[dict[str, float]]:
        """Measure the chat calls made inside the block: {'cost', 'latency_ms', 'calls'}."""
        start = self.last_call_id()
        out: dict[str, float] = {}
        try:
            yield out
        finally:
            cost, latency, calls = self.calls_since(start)
            out.update(cost=cost, latency_ms=latency, calls=calls)


# ---------------------------------------------------------------- suites registry

SuiteFn = Callable[[Sandbox, dict[str, Any]], SuiteResult]
SUITES: dict[str, SuiteFn] = {}


def suite(name: str) -> Callable[[SuiteFn], SuiteFn]:
    def register(fn: SuiteFn) -> SuiteFn:
        SUITES[name] = fn
        return fn

    return register


def run_suites(
    names: list[str],
    settings: Settings,
    *,
    options: dict[str, Any] | None = None,
    max_cost: float | None = None,
    record_to: sessionmaker[Session] | None = None,
) -> list[SuiteResult]:
    """Run suites in order, each in a fresh sandbox (no state leaks between suites).

    - `max_cost` is one cap for the whole call (default MAX_COST_USD_PER_RUN), shared:
      each suite gets what the previous ones left. Mock mode is never capped.
    - A suite that crashes is reported with score 0 and its error, so the gate fails.
    - A suite that hit the cap is flagged (`budget_refused`): its scores are incomplete.
    - In live mode, `record_to` receives a copy of every LLM call (purpose `eval:...`).
    """
    from citewise.core.tracing import span
    from citewise.evals import suites as _register  # noqa: F401  (fills SUITES)

    total = settings.max_cost_usd_per_run if max_cost is None else max_cost
    spent = 0.0
    results = []
    for name in names:
        if name not in SUITES:
            raise ValueError(f"unknown suite {name!r}; choose from {', '.join(SUITES)}")
        box = Sandbox(settings, max_cost=max(0.0, total - spent))
        try:
            with span("eval.suite", suite=name, mode=settings.citewise_mode):
                res = SUITES[name](box, dict(options or {}))
        except Exception as exc:  # a crashed suite is a failed suite, not a crashed gate
            log.exception("eval suite %s crashed", name)
            res = SuiteResult(name, "error", 0.0, {"error": f"{type(exc).__name__}: {exc}"})
        finally:
            if record_to is not None and not settings.is_mock:
                try:
                    box.export_calls(record_to)
                except Exception:  # the report still has the cost; say so loudly
                    log.exception("eval %s: could not copy LLM calls to the app DB", name)
            box.close()
        res.config.setdefault("mode", settings.citewise_mode)
        res.cost_usd = round(box.budget.spent_usd, 6)
        spent += box.budget.spent_usd
        if box.budget.refused:
            res.metrics["budget_refused"] = box.budget.refused
            res.notes.append(
                f"Spend cap reached: {box.budget.refused} call(s) refused, so these scores are "
                "incomplete. Raise --max-cost."
            )
        results.append(res)
    return results


# ---------------------------------------------------------------- gate + storage


@dataclass
class GateCheck:
    suite: str
    metric: str
    baseline: float | None
    score: float
    delta: float | None
    ok: bool
    reason: str = ""


def _fail(suite: str, what: str, reason: str, score: float = 0.0) -> GateCheck:
    return GateCheck(suite, what, None, score, None, False, reason)


def gate(
    results: list[SuiteResult], baseline: dict[str, Any], tolerance: float = GATE_TOLERANCE
) -> list[GateCheck]:
    """Fail a suite if:
    - any gated metric scores more than `tolerance` points below its baseline;
    - a metric the baseline gates is missing from the run (renamed or removed);
    - it ran on a different dataset (hash) or number of cases than the baseline;
    - it crashed, or the spend cap cut it short.
    A suite or metric with no baseline yet passes (create one with --write-baseline)."""
    checks: list[GateCheck] = []
    suites = baseline.get("suites", {})
    for r in results:
        if r.main_metric == "error":
            checks.append(_fail(r.suite, "error", "crashed"))
            continue
        if r.metrics.get("budget_refused"):
            checks.append(_fail(r.suite, "budget", "spend cap hit: scores are incomplete"))
        got = r.all_gated()
        b = suites.get(r.suite)
        if b is None:
            checks += [GateCheck(r.suite, m, None, v, None, True) for m, v in got.items()]
            continue
        sha = (r.config.get("dataset") or {}).get("sha256")
        if b.get("dataset_sha") and sha and b["dataset_sha"] != sha:
            reason = f"dataset changed ({b['dataset_sha']} -> {sha}): rewrite the baseline"
            checks.append(_fail(r.suite, "dataset", reason))
        if b.get("n_cases") is not None and b["n_cases"] != r.n_cases:
            reason = f"{r.n_cases} cases vs {b['n_cases']} in the baseline"
            checks.append(_fail(r.suite, "n_cases", reason, float(r.n_cases)))
        base_vals = {b.get("main_metric", r.main_metric): b.get("score"), **b.get("gated", {})}
        for metric, base in base_vals.items():
            if base is None:
                continue
            if metric not in got:
                checks.append(
                    GateCheck(
                        r.suite,
                        metric,
                        float(base),
                        0.0,
                        None,
                        False,
                        "gated in the baseline but missing from this run",
                    )
                )
                continue
            delta = got[metric] - float(base)
            checks.append(
                GateCheck(r.suite, metric, float(base), got[metric], delta, delta >= -tolerance)
            )
        checks += [
            GateCheck(r.suite, m, None, v, None, True) for m, v in got.items() if m not in base_vals
        ]
    return checks


def baseline_doc(
    results: list[SuiteResult], previous: dict[str, Any] | None = None
) -> dict[str, Any]:
    suites = dict((previous or {}).get("suites", {}))
    for r in results:
        if r.main_metric == "error":
            continue
        suites[r.suite] = {
            "main_metric": r.main_metric,
            "score": round(r.score, 2),
            "gated": {k: round(v, 2) for k, v in r.gated.items()},
            "n_cases": r.n_cases,
            "dataset_sha": (r.config.get("dataset") or {}).get("sha256"),
            "variant": r.variant,
        }
    return {
        "note": "Mock-mode baselines for the CI gate (citewise eval run --write-baseline). "
        f"A suite fails CI if any gated metric drops more than {GATE_TOLERANCE:g} points.",
        "updated": datetime.now(UTC).date().isoformat(),
        "git_sha": git_sha(),
        "suites": dict(sorted(suites.items())),
    }


HEAVY_DETAIL = ("markdown", "passages")  # kept in the label queue, not in reports or the DB


def slim_detail(detail: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in detail.items() if k not in HEAVY_DETAIL}


def store(results: list[SuiteResult], factory: sessionmaker[Session], trace_id: str | None) -> int:
    """Write runs + per-case results. Returns the number of runs stored."""
    from citewise.models.evals import EvalResult, EvalRun

    with factory() as s:
        for r in results:
            run = EvalRun(
                suite=r.suite,
                mode=str(r.config.get("mode", "mock")),
                variant=r.variant[:200],
                config=r.config,
                main_metric=r.main_metric,
                score=r.score,
                metrics=r.metrics,
                n_cases=r.n_cases,
                cost_usd=r.cost_usd,
                trace_id=trace_id,
            )
            s.add(run)
            s.flush()
            s.add_all(
                EvalResult(
                    eval_run_id=run.id,
                    case_id=i.case_id[:64],
                    score=i.score,
                    passed=i.passed,
                    cost_usd=i.cost_usd,
                    latency_ms=i.latency_ms,
                    detail=slim_detail(i.detail),
                    error=i.error,
                )
                for i in r.items
            )
        s.commit()
    return len(results)


def summary_table(results: list[SuiteResult], checks: list[GateCheck] | None = None) -> str:
    by = {(c.suite, c.metric): c for c in checks or []}
    head = (
        f"{'suite':<10} {'metric':<22} {'score':>6} {'base':>6} {'delta':>6} "
        f"{'cases':>5} {'cost $':>8}  gate"
    )
    lines = [head, "-" * len(head)]
    for r in results:
        for n, (metric, value) in enumerate(r.all_gated().items()):
            c = by.get((r.suite, metric)) or by.get((r.suite, "error"))
            base = "-" if c is None or c.baseline is None else f"{c.baseline:.1f}"
            delta = "-" if c is None or c.delta is None else f"{c.delta:+.1f}"
            verdict = "" if c is None else ("ok" if c.ok else "FAIL")
            first = n == 0
            name = r.suite if first else ""
            cases = f"{r.n_cases:>5}" if first else " " * 5
            cost = f"{r.cost_usd:>8.4f}" if first else " " * 8
            lines.append(
                f"{name:<10} {metric:<22} {value:>6.1f} {base:>6} {delta:>6} {cases} {cost}  "
                f"{verdict}"
            )
    return "\n".join(lines)
