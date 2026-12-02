"""Module 8: demo seed and the dashboard's read endpoints (mock mode, SQLite)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from citewise.api.main import app
from citewise.core.config import get_settings
from citewise.core.db import Base, get_db, get_session_factory
from citewise.models.brand import Brand
from citewise.models.collect import Run
from citewise.models.content import ContentItem
from citewise.models.crawl import CrawlIngest
from citewise.models.evals import EvalRun
from citewise.services.demo import has_data, seed_demo


@pytest.fixture(scope="module")
def demo_db() -> Iterator[sqlite3.Connection]:
    get_settings.cache_clear()
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(eng)
    factory = sessionmaker(bind=eng, expire_on_commit=False)
    seed_demo(
        factory,
        get_settings(),
        weeks=2,
        size=12,
        log_lines=3_000,
        with_evals=False,
        say=lambda _: None,
    )
    raw = eng.raw_connection().driver_connection
    assert isinstance(raw, sqlite3.Connection)
    yield raw
    eng.dispose()


@pytest.fixture
def demo(demo_db: sqlite3.Connection) -> Iterator[tuple[TestClient, sessionmaker[Session]]]:
    clone = sqlite3.connect(":memory:", check_same_thread=False)
    demo_db.backup(clone)
    eng = create_engine("sqlite://", creator=lambda: clone, poolclass=StaticPool)
    factory = sessionmaker(bind=eng, expire_on_commit=False)

    def _db() -> Iterator[Session]:
        with factory() as s:
            yield s

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_session_factory] = lambda: factory
    with TestClient(app) as c:
        yield c, factory
    app.dependency_overrides.clear()
    eng.dispose()


def _brand_id(factory: sessionmaker[Session], name: str = "Stridelab") -> int:
    with factory() as s:
        return int(s.scalar(select(Brand.id).where(Brand.name == name)))  # type: ignore[arg-type]


def test_demo_seed_builds_every_page_from_the_pipeline(demo: Any) -> None:
    _, factory = demo
    assert has_data(factory)
    with factory() as s:
        runs = s.scalars(select(Run).order_by(Run.id)).all()
        assert len(runs) == 4 and all(r.status == "completed" for r in runs)
        stride = [r for r in runs if r.brand_id == _brand_id(factory)]
        assert (stride[1].created_at - stride[0].created_at).days == 7  # weekly, back-dated
        assert (
            s.scalar(
                select(func.count())
                .select_from(ContentItem)
                .where(ContentItem.status == "awaiting_approval")
            )
            >= 2
        )
        assert s.scalar(select(func.count()).select_from(CrawlIngest)) == 2


def test_demo_seed_refuses_live_mode() -> None:
    live = get_settings().model_copy(update={"citewise_mode": "live"})
    with pytest.raises(RuntimeError, match="mock mode only"):
        seed_demo(None, live)  # type: ignore[arg-type]


def test_timeline_trend_and_prompt_drilldown(demo: Any) -> None:
    c, factory = demo
    bid = _brand_id(factory)
    tl = c.get(f"/brands/{bid}/timeline").json()
    assert len(tl) == 2 and tl[0]["created_at"] < tl[1]["created_at"]
    trend = c.get(f"/brands/{bid}/metrics", params={"by": "run"}).json()
    assert {s["slice"] for s in trend["slices"]} == {str(r["run_id"]) for r in tl}
    pv = c.get(f"/brands/{bid}/prompt-visibility").json()
    assert pv["prompts"] and pv["topics"]
    p = pv["prompts"][0]
    assert set(p["engines"]) == {"openai", "anthropic", "gemini", "perplexity"}
    assert p["mentioned_in"] == sum(e["mentioned"] for e in p["engines"].values())
    ans = c.get(f"/brands/{bid}/prompts/{p['prompt_id']}/answers").json()
    assert len(ans["answers"]) == 4 and ans["brand"]["name"] == "Stridelab"
    for a in ans["answers"]:
        assert a["text"] and a["extracted"]
        assert a["engine"] in p["engines"]
        mentioned = any(m["is_brand"] for m in a["mentions"])
        assert mentioned == p["engines"][a["engine"]]["mentioned"]


def test_drilldown_errors(demo: Any) -> None:
    c, factory = demo
    bid = _brand_id(factory)
    other = _brand_id(factory, "Taskflow")
    pid = c.get(f"/brands/{other}/prompt-visibility").json()["prompts"][0]["prompt_id"]
    assert c.get(f"/brands/{bid}/prompts/{pid}/answers").status_code == 404  # another brand's
    assert c.get(f"/brands/{bid}/prompt-visibility", params={"run_id": 9999}).status_code == 404
    linear = _brand_id(factory, "Linear")  # seeded brand without scans
    assert c.get(f"/brands/{linear}/prompt-visibility").status_code == 409
    assert c.get(f"/brands/{linear}/timeline").json() == []


def test_ops_evals_reports_latest_per_suite_with_baseline(demo: Any) -> None:
    c, factory = demo
    with factory() as s:
        for score in (50.0, 76.6):
            run = EvalRun(suite="content", mode="mock", variant="default", config={},
                          main_metric="quality", score=score, n_cases=12, cost_usd=0.6,
                          metrics={"pass_rate": 0.2, "by": {"x": 1}})  # fmt: skip
            s.add(run)
            s.commit()
    [row] = c.get("/ops/evals").json()["suites"]
    assert row["score"] == 76.6 and row["baseline"] is not None
    assert "by" not in row["metrics"]  # nested metrics are left out of the summary


def test_readonly_mode_blocks_writes(demo: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    c, factory = demo
    monkeypatch.setenv("READONLY", "true")
    get_settings.cache_clear()
    try:
        with factory() as s:
            item = s.scalar(select(ContentItem).where(ContentItem.status == "awaiting_approval"))
            assert item is not None
        r = c.post(f"/content/{item.id}/approve", json={"comment": ""})
        assert r.status_code == 403 and "read-only" in r.json()["detail"]
        assert c.get("/brands").status_code == 200
    finally:
        monkeypatch.delenv("READONLY")
        get_settings.cache_clear()


def test_cors_allows_the_dashboard_origin(demo: Any) -> None:
    c, _ = demo
    r = c.options(
        "/brands",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert r.headers.get("access-control-allow-origin") == "http://localhost:3000"


# ---------------------------------------------------------------- code-review fixes


def test_api_token_guards_everything_but_health(demo: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    c, _ = demo
    monkeypatch.setenv("API_TOKEN", "s3cret-token")
    get_settings.cache_clear()
    try:
        assert c.get("/health").status_code in (200, 503)  # open for load balancers
        assert c.get("/brands").status_code == 401
        assert c.get("/brands", headers={"Authorization": "Bearer wrong"}).status_code == 401
        assert c.get("/brands", headers={"Authorization": "Bearer s3cret-token"}).status_code == 200
        assert c.post("/content/1/approve", json={}).status_code == 401
    finally:
        monkeypatch.delenv("API_TOKEN")
        get_settings.cache_clear()


def _fresh(demo_db: sqlite3.Connection) -> sessionmaker[Session]:
    clone = sqlite3.connect(":memory:", check_same_thread=False)
    demo_db.backup(clone)
    eng = create_engine("sqlite://", creator=lambda: clone, poolclass=StaticPool)
    return sessionmaker(bind=eng, expire_on_commit=False)


def _counts(factory: sessionmaker[Session]) -> tuple[int, int, int]:
    with factory() as s:
        return (
            int(s.scalar(select(func.count()).select_from(Run)) or 0),
            int(s.scalar(select(func.count()).select_from(ContentItem)) or 0),
            int(s.scalar(select(func.count()).select_from(CrawlIngest)) or 0),
        )


SMALL = {"weeks": 2, "size": 12, "log_lines": 3_000, "with_evals": False, "say": lambda _: None}


def test_ensure_demo_is_idempotent_and_rebuilds_partial_seeds(demo_db: sqlite3.Connection) -> None:
    from citewise.models.meta import AppMeta
    from citewise.services.demo import MARKER, demo_state, ensure_demo

    factory = _fresh(demo_db)
    settings = get_settings()
    assert demo_state(factory) == "seeded"
    before = _counts(factory)
    assert ensure_demo(factory, settings, **SMALL)[0] == "already seeded"
    assert _counts(factory) == before  # a second boot adds nothing

    with factory() as s:  # simulate a seed that died before writing the marker
        s.delete(s.get(AppMeta, MARKER))
        s.commit()
    assert demo_state(factory) == "partial"
    assert ensure_demo(factory, settings, **SMALL)[0] == "seeded"
    assert _counts(factory) == before and demo_state(factory) == "seeded"  # rebuilt, not doubled

    assert ensure_demo(factory, settings, reset=True, **SMALL)[0] == "seeded"
    assert _counts(factory) == before


def test_ensure_demo_never_mixes_into_real_data(demo_db: sqlite3.Connection) -> None:
    from citewise.services.demo import demo_state, ensure_demo, reset_demo

    factory = _fresh(demo_db)
    reset_demo(factory)
    assert _counts(factory) == (0, 0, 0) and demo_state(factory) == "empty"
    with factory() as s:
        linear = s.scalar(select(Brand).where(Brand.name == "Linear"))
        assert linear is not None
        s.add(
            Run(
                brand_id=linear.id,
                engines=["openai"],
                models={},
                prompt_ids=[],
                max_cost_usd=1.0,
                mode="live",
            )
        )
        s.commit()
    assert demo_state(factory) == "user_data"
    assert ensure_demo(factory, get_settings(), **SMALL)[0].startswith("skipped")
    assert _counts(factory)[0] == 1


def test_demo_seed_cli_refuses_to_reseed_without_flags(cli_db: str) -> None:
    from typer.testing import CliRunner

    from citewise.cli import app as cli
    from citewise.core.db import get_sessionmaker

    with get_sessionmaker()() as s:
        s.add(Brand(name="Acme", domain="acme.example", category="x"))
        s.commit()
        acme = s.scalar(select(Brand.id).where(Brand.name == "Acme"))
        s.add(
            Run(
                brand_id=acme,
                engines=["openai"],
                models={},
                prompt_ids=[],
                max_cost_usd=1.0,
                mode="live",
            )
        )
        s.commit()
    r = CliRunner().invoke(cli, ["demo", "seed"])
    assert r.exit_code == 1 and "--reset" in r.output
    r = CliRunner().invoke(cli, ["demo", "seed", "--if-empty"])
    assert r.exit_code == 0 and "non-demo" in r.output
