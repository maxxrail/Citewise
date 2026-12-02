"""Read endpoints the dashboard needs that the module APIs don't already serve (Module 8):
per-prompt visibility for the topic table, the prompt drill-down (every engine's answer
with mentions and citations), the run timeline, and the latest eval scores."""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from citewise.core.config import REPO_ROOT
from citewise.core.db import get_db
from citewise.models.brand import Brand
from citewise.models.collect import Answer, Citation, Run
from citewise.models.evals import EvalRun
from citewise.models.extract import AnswerExtraction, Mention
from citewise.models.panel import Prompt, Topic
from citewise.schemas.dashboard import EvalsOut, PromptAnswersOut, PromptVisibilityOut, RunRow
from citewise.services.metrics.visibility import NoExtractionsError, latest_extracted_run

router = APIRouter(tags=["dashboard"])


def _brand(db: Session, brand_id: int) -> Brand:
    brand = db.get(Brand, brand_id)
    if brand is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found")
    return brand


def _run_id(db: Session, brand: Brand, run_id: int | None) -> int:
    if run_id is not None:
        run = db.get(Run, run_id)
        if run is None or run.brand_id != brand.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
        return run_id
    try:
        return latest_extracted_run(db, brand.id)
    except NoExtractionsError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/brands/{brand_id}/prompt-visibility", response_model=PromptVisibilityOut)
def prompt_visibility(
    brand_id: int,
    run_id: int | None = Query(None, description="Default: the latest extracted run."),
    topic: int | None = Query(None, description="Only prompts in this topic."),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Per prompt in the run: which engines mention the brand, and at what rank."""
    brand = _brand(db, brand_id)
    rid = _run_id(db, brand, run_id)
    q = (
        select(
            Answer.id,
            Answer.engine,
            Answer.ok,
            Prompt.id,
            Prompt.text,
            Prompt.intent,
            Prompt.topic_id,
        )
        .join(Prompt, Prompt.id == Answer.prompt_id)
        .where(Answer.run_id == rid)
    )
    if topic is not None:
        q = q.where(Prompt.topic_id == topic)
    rows = db.execute(q).all()
    brand_rank: dict[int, int | None] = {}
    for aid, rank in db.execute(
        select(Mention.answer_id, Mention.rank).where(
            Mention.answer_id.in_([r[0] for r in rows]), Mention.is_brand.is_(True)
        )
    ).all():
        best = brand_rank.get(aid)
        # Several brand mentions (alias + name): keep the best (lowest) rank.
        brand_rank[aid] = rank if best is None else best if rank is None else min(best, rank)
    prompts: dict[int, dict[str, Any]] = {}
    for aid, engine, ok, pid, text, intent, topic_id in rows:
        p = prompts.setdefault(pid, {"prompt_id": pid, "text": text, "intent": intent,
                                     "topic_id": topic_id, "engines": {}})  # fmt: skip
        p["engines"][engine] = {
            "ok": ok,
            "mentioned": aid in brand_rank,
            "rank": brand_rank.get(aid),
            "answer_id": aid,
        }
    out = sorted(prompts.values(), key=lambda p: (p["topic_id"] or 0, p["text"]))
    for p in out:
        p["mentioned_in"] = sum(e["mentioned"] for e in p["engines"].values())
    topics = {
        str(t.id): t.label for t in db.scalars(select(Topic).where(Topic.brand_id == brand.id))
    }
    return {"run_id": rid, "topics": topics, "prompts": out}


@router.get("/brands/{brand_id}/prompts/{prompt_id}/answers", response_model=PromptAnswersOut)
def prompt_answers(
    brand_id: int,
    prompt_id: int,
    run_id: int | None = Query(None, description="Default: the latest extracted run."),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """The drill-down: each engine's answer to one prompt, with the brand and competitor
    mentions (for highlighting) and the cited sources."""
    brand = _brand(db, brand_id)
    prompt = db.get(Prompt, prompt_id)
    if prompt is None or prompt.brand_id != brand.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prompt not found")
    rid = _run_id(db, brand, run_id)
    answers = db.scalars(
        select(Answer)
        .where(Answer.run_id == rid, Answer.prompt_id == prompt_id)
        .order_by(Answer.engine)
    ).all()
    ids = [a.id for a in answers]
    mentions: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for m in db.scalars(select(Mention).where(Mention.answer_id.in_(ids)).order_by(Mention.rank)):
        mentions[m.answer_id].append(
            {
                "entity": m.entity,
                "canonical": m.canonical,
                "type": m.entity_type,
                "is_brand": m.is_brand,
                "rank": m.rank,
                "sentiment": m.sentiment_label,
                "recommended": m.is_recommended,
            }
        )
    cites: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for c in db.scalars(
        select(Citation).where(Citation.answer_id.in_(ids)).order_by(Citation.position)
    ):
        cites[c.answer_id].append(
            {"url": c.url, "domain": c.domain, "title": c.title, "position": c.position}
        )
    extracted = set(
        db.scalars(select(AnswerExtraction.answer_id).where(AnswerExtraction.answer_id.in_(ids)))
    )
    return {
        "run_id": rid,
        "prompt": {
            "id": prompt.id,
            "text": prompt.text,
            "intent": prompt.intent,
            "topic_id": prompt.topic_id,
        },
        "brand": {"name": brand.name, "aliases": list(brand.aliases), "domain": brand.domain},
        "answers": [
            {
                "id": a.id,
                "engine": a.engine,
                "model": a.model,
                "ok": a.ok,
                "text": a.text,
                "extracted": a.id in extracted,
                "mentions": mentions[a.id],
                "citations": cites[a.id],
            }
            for a in answers
        ],
    }


@router.get("/brands/{brand_id}/timeline", response_model=list[RunRow])
def timeline(brand_id: int, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """Runs with their dates, oldest first (labels for the trend chart)."""
    brand = _brand(db, brand_id)
    runs = db.scalars(
        select(Run).where(Run.brand_id == brand.id).order_by(Run.created_at, Run.id)
    ).all()
    return [
        {"run_id": r.id, "created_at": r.created_at, "status": r.status, "engines": r.engines,
         "answers": r.done, "cost_usd": round(r.cost_usd, 4), "mode": r.mode}
        for r in runs
    ]  # fmt: skip


@router.get("/ops/evals", response_model=EvalsOut)
def latest_evals(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Newest stored score per eval suite, with the CI baseline for comparison."""
    latest: dict[str, EvalRun] = {}
    for r in db.scalars(select(EvalRun).order_by(EvalRun.created_at.desc(), EvalRun.id.desc())):
        latest.setdefault(r.suite, r)
    path = REPO_ROOT / "evals" / "baselines" / "baseline.json"
    baseline = (
        json.loads(path.read_text(encoding="utf-8")).get("suites", {}) if path.exists() else {}
    )
    return {
        "suites": [
            {
                "suite": s,
                "main_metric": r.main_metric,
                "score": round(r.score, 2),
                "mode": r.mode,
                "n_cases": r.n_cases,
                "cost_usd": r.cost_usd,
                "created_at": r.created_at,
                "metrics": {k: v for k, v in r.metrics.items() if not isinstance(v, (dict, list))},
                "baseline": (baseline.get(s) or {}).get("score"),
            }
            for s, r in sorted(latest.items())
        ],
    }
