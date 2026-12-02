"""AI crawler analytics over the API (Module 7): the report, and the ingests behind it.
Ingest stays a CLI/worker job: a 100 MB log is not a request body."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from citewise.core.db import get_db
from citewise.models.brand import Brand
from citewise.models.crawl import CrawlIngest
from citewise.services.crawl.metrics import build_report

router = APIRouter(tags=["crawl"])


def _brand(db: Session, brand_id: int) -> Brand:
    brand = db.get(Brand, brand_id)
    if brand is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found")
    return brand


@router.get("/brands/{brand_id}/crawl/report")
def crawl_report(
    brand_id: int,
    days: int | None = Query(None, ge=1, le=365, description="Last N days of the log."),
    top: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return build_report(db, _brand(db, brand_id), days=days, top=top).as_dict()


@router.get("/brands/{brand_id}/crawl/ingests")
def crawl_ingests(brand_id: int, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    _brand(db, brand_id)
    rows = db.scalars(
        select(CrawlIngest).where(CrawlIngest.brand_id == brand_id).order_by(CrawlIngest.id.desc())
    ).all()
    return [
        {
            "id": r.id, "source": r.source, "fmt": r.fmt, "lines": r.lines, "parsed": r.parsed,
            "bot_hits": r.bot_hits, "referral_hits": r.referral_hits, "other_hits": r.other_hits,
            "first_ts": r.first_ts, "last_ts": r.last_ts, "seconds": r.seconds,
            "peak_mb": r.peak_mb, "created_at": r.created_at,
            "overlaps": r.stats.get("overlaps", []),
        }
        for r in rows
    ]  # fmt: skip
