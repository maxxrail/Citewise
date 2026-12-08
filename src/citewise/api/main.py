"""FastAPI app. Run with `uv run uvicorn citewise.api.main:app --reload`."""

from __future__ import annotations

import hmac
import logging
from collections.abc import Awaitable, Callable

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


OPEN_PATHS = {"/health"}


@app.middleware("http")
async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """API_TOKEN: bearer auth on everything but /health (CORS preflights pass through).
    READONLY=true: the public demo serves reads only (no approvals, no scans)."""
    s = get_settings()
    token = s.api_token.get_secret_value() if s.api_token else ""
    if token and request.method != "OPTIONS" and request.url.path not in OPEN_PATHS:
        given = request.headers.get("authorization", "")
        if not hmac.compare_digest(given.encode(), f"Bearer {token}".encode()):
            return JSONResponse(
                status_code=401,
                content={"detail": "Missing or wrong API token."},
                headers={"WWW-Authenticate": "Bearer"},
            )
    if s.readonly and request.method not in ("GET", "HEAD", "OPTIONS"):
        return JSONResponse(status_code=403, content={"detail": "This is a read-only demo."})
    response: Response = await call_next(request)
    return response


if (
    get_settings().citewise_mode == "live"
    and not get_settings().readonly
    and not get_settings().api_token
):
    logging.getLogger(__name__).warning(
        "Live mode, writable, and no API_TOKEN: anyone who can reach this API can start paid "
        "scans. Set API_TOKEN (and send it from the dashboard) before exposing it."
    )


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
