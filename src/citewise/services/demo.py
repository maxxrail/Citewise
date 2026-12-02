"""`citewise demo seed`: a complete demo workspace, built by the real pipeline in mock mode.

Nothing here writes chart data directly. Every number on the dashboard comes from the
same code a real scan uses: the mock panel is generated and clustered, then each "week" a
fresh stratified panel sample (a different seed) is scanned across the four engines and
extracted, so the trend lines reflect real variation between samples, not a drawn curve.
After that: the brand KB is ingested and the newest scan fact-checked, content
opportunities are found and two drafts are taken to the approval queue, a synthetic
access log is ingested for the crawler page, and the eval suites are run and stored.

Runs are back-dated one week apart (created/started/finished), which is the only
synthetic part, and the reason the command refuses to run in live mode.
"""

from __future__ import annotations

import asyncio
import importlib.util
import logging
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from citewise.core.config import REPO_ROOT, Settings

log = logging.getLogger(__name__)
DEMO_BRANDS = ("Stridelab", "Taskflow")  # the brands with recorded mock panel sources
ENGINES = ["openai", "anthropic", "gemini", "perplexity"]


MARKER = "demo_seeded"
LOCK_ID = 7_310_208  # pg_advisory_lock key: one demo seed at a time across processes


def has_data(factory: sessionmaker[Session]) -> bool:
    from citewise.models.collect import Run

    with factory() as s:
        return bool(s.scalar(select(func.count()).select_from(Run)))


def demo_state(factory: sessionmaker[Session]) -> str:
    """seeded: complete (marker written last). partial: demo brands have data but no
    marker (a seed died). user_data: someone else's scans exist, so leave it alone.
    empty: nothing yet."""
    from citewise.models.brand import Brand
    from citewise.models.collect import Run
    from citewise.models.meta import AppMeta

    with factory() as s:
        if s.get(AppMeta, MARKER) is not None:
            return "seeded"
        rows = s.execute(
            select(Brand.name, func.count(Run.id))
            .join(Run, Run.brand_id == Brand.id)
            .group_by(Brand.name)
        ).all()
    demo = sum(n for name, n in rows if name in DEMO_BRANDS)
    other = sum(n for name, n in rows if name not in DEMO_BRANDS)
    if demo:
        return "partial"
    return "user_data" if other else "empty"


def reset_demo(factory: sessionmaker[Session]) -> int:
    """Delete everything the demo seed creates for the demo brands (children first, so it
    works without database-enforced cascades too) and the marker. Other brands, the
    llm_calls cost log and eval history are kept. Returns the number of brands reset."""
    from sqlalchemy import delete

    from citewise.models.brand import Brand
    from citewise.models.collect import Answer, Citation, Run, Schedule
    from citewise.models.content import (
        ContentItem,
        ContentOpportunity,
        ContentReview,
        ContentVersion,
    )
    from citewise.models.crawl import CrawlEvent, CrawlIngest
    from citewise.models.extract import AnswerExtraction, Mention
    from citewise.models.kb import AnswerFactcheck, Claim, KBChunk, KBDoc
    from citewise.models.meta import AppMeta
    from citewise.models.panel import Prompt, Topic

    with factory() as s:
        ids = list(s.scalars(select(Brand.id).where(Brand.name.in_(DEMO_BRANDS))))
        if ids:
            runs = select(Run.id).where(Run.brand_id.in_(ids))
            answers = select(Answer.id).where(Answer.run_id.in_(runs))
            items = select(ContentItem.id).where(ContentItem.brand_id.in_(ids))
            for stmt in (
                delete(Claim).where(Claim.answer_id.in_(answers)),
                delete(AnswerFactcheck).where(AnswerFactcheck.answer_id.in_(answers)),
                delete(Mention).where(Mention.answer_id.in_(answers)),
                delete(AnswerExtraction).where(AnswerExtraction.answer_id.in_(answers)),
                delete(Citation).where(Citation.answer_id.in_(answers)),
                delete(Answer).where(Answer.run_id.in_(runs)),
                delete(Run).where(Run.brand_id.in_(ids)),
                delete(Schedule).where(Schedule.brand_id.in_(ids)),
                delete(ContentReview).where(ContentReview.item_id.in_(items)),
                delete(ContentVersion).where(ContentVersion.item_id.in_(items)),
                delete(ContentItem).where(ContentItem.brand_id.in_(ids)),
                delete(ContentOpportunity).where(ContentOpportunity.brand_id.in_(ids)),
                delete(CrawlEvent).where(CrawlEvent.brand_id.in_(ids)),
                delete(CrawlIngest).where(CrawlIngest.brand_id.in_(ids)),
                delete(KBChunk).where(KBChunk.brand_id.in_(ids)),
                delete(KBDoc).where(KBDoc.brand_id.in_(ids)),
                delete(Prompt).where(Prompt.brand_id.in_(ids)),
                delete(Topic).where(Topic.brand_id.in_(ids)),
            ):
                s.execute(stmt)
        s.execute(delete(AppMeta).where(AppMeta.key == MARKER))
        s.commit()
    return len(ids)


@contextmanager
def demo_lock(factory: sessionmaker[Session]) -> Iterator[None]:
    """Serialise seeds across processes on Postgres (two app machines booting at once
    must not both seed). A no-op on SQLite, which tests and single processes use."""
    with factory() as s:
        if s.get_bind().dialect.name != "postgresql":
            yield
            return
        s.execute(text("SELECT pg_advisory_lock(:k)"), {"k": LOCK_ID})
        try:
            yield
        finally:
            s.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": LOCK_ID})
            s.commit()


def ensure_demo(
    factory: sessionmaker[Session], settings: Settings, *, reset: bool = False, **kw: Any
) -> tuple[str, dict[str, Any] | None]:
    """The one entry point (CLI and container start). Under the lock: a complete demo is
    left alone, a partial one is reset and re-seeded, someone's real data is never mixed
    with demo data, and `reset=True` rebuilds the demo brands from scratch."""
    with demo_lock(factory):
        state = demo_state(factory)
        if state == "seeded" and not reset:
            return "already seeded", None
        if state == "user_data" and not reset:
            return "skipped: this database holds non-demo scans", None
        if state in ("partial", "seeded") or reset:
            reset_demo(factory)
        return "seeded", seed_demo(factory, settings, **kw)


def _gen_logs_module() -> Any:
    path = REPO_ROOT / "scripts" / "gen_logs.py"
    spec = importlib.util.spec_from_file_location("citewise_gen_logs", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["citewise_gen_logs"] = mod
    spec.loader.exec_module(mod)
    return mod


def seed_demo(
    factory: sessionmaker[Session],
    settings: Settings,
    *,
    weeks: int = 4,
    size: int = 40,
    log_lines: int = 60_000,
    with_evals: bool = True,
    say: Callable[[str], None] = print,
) -> dict[str, Any]:
    if not settings.is_mock:
        raise RuntimeError(
            "demo seed runs in mock mode only (it back-dates runs): set CITEWISE_MODE=mock"
        )
    from citewise.models.collect import Run
    from citewise.models.content import ContentOpportunity
    from citewise.providers import get_chat_provider, get_embedder
    from citewise.services.brands import seed_brands
    from citewise.services.collect.runner import create_run, execute_run
    from citewise.services.content.opportunities import refresh_opportunities
    from citewise.services.content.pipeline import Deps, create_item, run_item
    from citewise.services.crawl.ingest import ingest_file
    from citewise.services.extract.runner import extract_run
    from citewise.services.factcheck.runner import factcheck_run
    from citewise.services.kb.ingest import collect_docs, ingest
    from citewise.services.panel.cluster import cluster_brand
    from citewise.services.panel.common import resolve_brand
    from citewise.services.panel.generate import generate_panel
    from citewise.services.panel.select import build_panel

    chat = get_chat_provider(settings=settings, session_factory=factory)
    embedder = get_embedder(settings=settings, session_factory=factory)
    summary: dict[str, Any] = {}
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    with factory() as s:
        seed_brands(s, settings.brands_dir)
        s.commit()

    for name in DEMO_BRANDS:
        say(f"{name}: panel")
        with factory() as s:
            brand = resolve_brand(s, name)
            generate_panel(s, brand, chat, embedder, settings)
            cluster_brand(s, brand, chat, settings, embedder=embedder)
            s.commit()
        run_ids = []
        for w in range(weeks):
            with factory() as s:
                brand = resolve_brand(s, name)
                build_panel(s, brand, size, seed=w)  # a different sample each week
                run = create_run(
                    s, brand, engines=ENGINES, size=size, max_cost=10.0, settings=settings
                )
                s.commit()
                run_id = run.id
            asyncio.run(execute_run(run_id, settings, factory))
            when = now - timedelta(weeks=weeks - 1 - w)
            with factory() as s:
                r = s.get(Run, run_id)
                assert r is not None
                r.created_at, r.started_at, r.finished_at = when, when, when + timedelta(minutes=7)
                s.commit()
            extract_run(factory, run_id, chat, settings)
            run_ids.append(run_id)
            say(f"{name}: week {w + 1}/{weeks} scanned and extracted (run {run_id})")

        with factory() as s:
            brand = resolve_brand(s, name)
            docs = collect_docs(
                str(settings.brands_dir.parent / "kb" / name.lower()), None, live=False
            )
            ingest(s, brand, docs, embedder, chunk_tokens=settings.kb_chunk_tokens,
                   overlap_tokens=settings.kb_chunk_overlap)  # fmt: skip
            s.commit()
        factcheck_run(factory, run_ids[-1], chat, embedder, settings)
        say(f"{name}: KB ingested, newest scan fact-checked")

        items = []
        with factory() as s:
            brand = resolve_brand(s, name)
            opps = refresh_opportunities(s, brand)
            picks: list[ContentOpportunity] = []
            for kind in ("gap", "fact_fix"):
                picks += [o for o in opps if o.kind == kind][:1]
            for opp in picks:
                items.append(create_item(s, opp).id)
            s.commit()
        deps = Deps(chat, embedder, settings)
        for item_id in items:
            run_item(factory, item_id, deps)
        say(f"{name}: {len(items)} content drafts waiting for approval")

        gen = _gen_logs_module()
        out = settings.brands_dir.parent / "logs" / f"demo_{name.lower()}.log"
        out.parent.mkdir(parents=True, exist_ok=True)
        start = now - timedelta(days=14)
        gen.write_combined(gen.Gen(len(name), start, 14, site=name.lower()).lines(log_lines), out)
        with factory() as s:
            brand = resolve_brand(s, name)
            s.expunge(brand)
        res = ingest_file(factory, brand, Path(out))
        say(f"{name}: {res.lines:,} log lines ingested ({res.bot_hits:,} AI bot hits)")
        summary[name] = {"runs": run_ids, "content_items": items, "crawl_ingest": res.ingest_id}

    if with_evals:
        from citewise.evals.harness import run_suites, store

        say("evals: running all suites (mock)")
        results = run_suites(
            ["extract", "intent", "retrieval", "factcheck", "content", "redteam"], settings
        )
        store(results, factory, None)
        summary["evals"] = {r.suite: round(r.score, 1) for r in results}
    from citewise.models.meta import AppMeta

    with factory() as s:  # written last: its presence means the seed completed
        s.merge(AppMeta(key=MARKER, value=datetime.now(UTC).isoformat(timespec="seconds")))
        s.commit()
    return summary
