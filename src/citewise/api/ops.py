"""Operational views over `llm_calls` (Module 6): what Citewise's own LLM use costs and how
fast it is, by purpose, model and day. Read-only."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from citewise.core.db import get_db
from citewise.evals.stats import percentile
from citewise.models.llm_call import LLMCall

router = APIRouter(prefix="/ops", tags=["ops"])

Dim = Literal["purpose", "model", "day", "provider", "kind"]


def _day(ts: datetime) -> str:
    # SQLite returns naive datetimes; they are stored as UTC.
    return (ts if ts.tzinfo else ts.replace(tzinfo=UTC)).astimezone(UTC).date().isoformat()


_COLUMNS = (
    LLMCall.created_at,
    LLMCall.purpose,
    LLMCall.model,
    LLMCall.provider,
    LLMCall.kind,
    LLMCall.tokens_in,
    LLMCall.tokens_out,
    LLMCall.cost_usd,
    LLMCall.latency_ms,
    LLMCall.ok,
)


def usage(
    db: Session, *, days: int, group_by: list[str], purpose: str | None = None
) -> dict[str, Any]:
    """Aggregate in Python: the window is bounded (<= 90 days) and percentiles are not
    portable SQL (Postgres has percentile_cont, SQLite has nothing). Only the columns the
    aggregates need are loaded (no ORM objects, no error text), so memory stays small."""
    since = datetime.now(UTC) - timedelta(days=days)
    q = select(*_COLUMNS).where(LLMCall.created_at >= since)
    if purpose:
        escaped = purpose.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        q = q.where(LLMCall.purpose.like(f"{escaped}%", escape="\\"))
    groups: dict[tuple[str, ...], list[Any]] = defaultdict(list)
    calls = db.execute(q).all()
    for c in calls:
        key = tuple(_day(c.created_at) if g == "day" else str(getattr(c, g)) for g in group_by)
        groups[key].append(c)

    def agg(rows: list[Any]) -> dict[str, Any]:
        lat = [r.latency_ms for r in rows if r.ok]
        return {
            "calls": len(rows),
            "failed": sum(not r.ok for r in rows),
            "tokens_in": sum(r.tokens_in for r in rows),
            "tokens_out": sum(r.tokens_out for r in rows),
            "cost_usd": round(sum(r.cost_usd for r in rows), 6),
            "latency_p50_ms": round(percentile(lat, 50)),
            "latency_p95_ms": round(percentile(lat, 95)),
        }

    rows = [
        {**dict(zip(group_by, key, strict=True)), **agg(v)}
        for key, v in sorted(groups.items(), key=lambda kv: kv[0])
    ]
    rows.sort(key=lambda r: -r["cost_usd"])
    return {
        "since": since.isoformat(timespec="seconds"),
        "days": days,
        "group_by": group_by,
        "total": agg(list(calls)),
        "rows": rows,
    }


@router.get("/llm-usage")
def llm_usage(
    days: int = Query(30, ge=1, le=90),
    group_by: list[Dim] = Query(["purpose", "model", "day"]),
    purpose: str | None = Query(None, description="Prefix filter, e.g. 'content.'"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Cost, tokens, failures and p50/p95 latency of Citewise's own LLM calls."""
    return usage(db, days=days, group_by=list(dict.fromkeys(group_by)), purpose=purpose)
