"""FastAPI app. Run with `uv run uvicorn citewise.api.main:app --reload`."""

from __future__ import annotations

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from citewise import __version__
from citewise.api import brands, content, crawl, dashboard, factcheck, metrics, ops, panel, runs
from citewise.core.config import get_settings
from citewise.core.db import get_db, ping

app = FastAPI(title="Citewise", version=__version__)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.middleware("http")
async def readonly_guard(request: Request, call_next):  # type: ignore[no-untyped-def]
    """CITEWISE_READONLY=true: the public demo serves reads only (no approvals, no scans)."""
    if get_settings().readonly and request.method not in ("GET", "HEAD", "OPTIONS"):
        return JSONResponse(status_code=403, content={"detail": "This is a read-only demo."})
    response: Response = await call_next(request)
    return response


app.include_router(brands.router)
app.include_router(panel.router)
app.include_router(runs.router)
app.include_router(metrics.router)
app.include_router(factcheck.router)
app.include_router(content.router)
app.include_router(ops.router)
app.include_router(crawl.router)
app.include_router(dashboard.router)


@app.get("/health")
def health(db: Session = Depends(get_db)) -> JSONResponse:
    db_ok = ping(db)
    return JSONResponse(
        status_code=200 if db_ok else 503,
        content={"status": "ok" if db_ok else "degraded", "db": "ok" if db_ok else "error"},
    )
