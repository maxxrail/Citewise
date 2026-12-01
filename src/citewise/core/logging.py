"""Logging for the CLI, API and workers: plain text by default, JSON lines with
LOG_FORMAT=json. Every record carries the current `trace_id` and `run_id` (context
variables, so they follow a scan run or an eval run across functions and asyncio tasks
without being passed around), which is what lets one LLM call's log line be joined to
its `llm_calls` row, its scan run and its trace."""

from __future__ import annotations

import contextvars
import json
import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

trace_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("trace_id", default=None)
run_id_var: contextvars.ContextVar[int | None] = contextvars.ContextVar("run_id", default=None)

# LogRecord attributes that are not user-supplied `extra=` fields.
_RESERVED = set(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {"message", "asctime"}


def new_trace_id() -> str:
    return uuid.uuid4().hex


def current_trace_id() -> str | None:
    return trace_id_var.get()


@contextmanager
def bind(*, trace_id: str | None = None, run_id: int | None = None) -> Iterator[str]:
    """Set trace_id (a new one if none is active and none given) and run_id for the block."""
    tid = trace_id or trace_id_var.get() or new_trace_id()
    t_tok = trace_id_var.set(tid)
    r_tok = run_id_var.set(run_id) if run_id is not None else None
    try:
        yield tid
    finally:
        trace_id_var.reset(t_tok)
        if r_tok is not None:
            run_id_var.reset(r_tok)


class ContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.trace_id = trace_id_var.get()
        record.run_id = run_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "trace_id": getattr(record, "trace_id", None),
            "run_id": getattr(record, "run_id", None),
        }
        for k, v in vars(record).items():
            if k not in _RESERVED and k not in out:
                out[k] = v if isinstance(v, str | int | float | bool | type(None)) else str(v)
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    def __init__(self) -> None:
        super().__init__("%(asctime)s %(levelname)s %(name)s: %(message)s")

    def format(self, record: logging.LogRecord) -> str:
        line = super().format(record)
        tags = [f"{k}={getattr(record, k)}" for k in ("run_id",) if getattr(record, k, None)]
        return f"{line} [{' '.join(tags)}]" if tags else line


def configure_logging(level: int | str | None = None, fmt: str | None = None) -> None:
    """Idempotent: replaces the root handler, so calling it twice doesn't double lines."""
    from citewise.core.config import get_settings

    s = get_settings()
    fmt = fmt or s.log_format
    handler = logging.StreamHandler()
    handler.addFilter(ContextFilter())
    handler.setFormatter(JsonFormatter() if fmt == "json" else TextFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level or s.log_level.upper())
    # One line per LLM call is the point of JSON logs; in a terminal it's noise.
    logging.getLogger("citewise.llm").setLevel(logging.INFO if fmt == "json" else logging.WARNING)
