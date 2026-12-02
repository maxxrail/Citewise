"""Stream a log file into crawl_events.

Memory is bounded by design, not by luck:
- the file is read line by line (generators end to end), never as a list;
- only AI-bot hits and AI-referred visits become rows, flushed every BATCH rows through
  SQLAlchemy Core `insert()` (executemany), so at most one batch is ever held;
- per-UA and per-IP lookups are cached in bounded LRU caches (bots.py);
- counters are plain dicts keyed by bot / status class (a few dozen keys).

Idempotent: the file's sha256 identifies the ingest. Ingesting the same file again for
the same brand deletes the previous ingest (its events cascade) and stores it afresh.
"""

from __future__ import annotations

import hashlib
import logging
import time
import tracemalloc
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Table, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from citewise.models.brand import Brand
from citewise.models.crawl import CrawlEvent, CrawlIngest
from citewise.services.crawl import bots
from citewise.services.crawl.parse import Format, detect_format, iter_hits, open_log

log = logging.getLogger(__name__)
BATCH = 5_000
# Core insert on the Table, not the ORM entity: ORM bulk inserts split a batch into one
# executemany per run of rows with the same NULL columns, and bot rows (product NULL) and
# referral rows (bot NULL) interleave, so 5k rows became ~400 round trips (421 s for 500k
# lines against Postgres in Docker). Core batches the whole list (insertmanyvalues).
EVENTS: Table = CrawlEvent.__table__  # type: ignore[assignment]
MAX_PATH = 2_000  # a scanner's 50 kB URL must not become a 50 kB row


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def clean_path(target: str) -> str:
    """Path without query or fragment (metrics group by page, not by tracking params)."""
    p = target.split("?", 1)[0].split("#", 1)[0] or "/"
    if "://" in p:  # absolute-form request target ("GET http://host/x")
        p = "/" + p.split("://", 1)[1].partition("/")[2]
    return p[:MAX_PATH]


@dataclass
class IngestResult:
    ingest_id: int
    lines: int
    parsed: int
    skipped: int
    other_hits: int
    bot_hits: int
    referral_hits: int
    seconds: float
    peak_mb: float | None
    replaced: bool
    stats: dict[str, Any]

    @property
    def lines_per_s(self) -> float:
        return self.lines / self.seconds if self.seconds else 0.0


class IngestError(RuntimeError):
    """An ingest that can't proceed (e.g. the same file is being ingested right now)."""


PROXY_SUSPECT = 0.9  # share of a vendor's hits that are "spoofed" before we suspect a proxy
PROXY_MIN_HITS = 50


def ingest_file(
    factory: sessionmaker[Session],
    brand: Brand,
    path: Path,
    *,
    fmt: Format | None = None,
    measure_memory: bool = False,
    progress: Callable[[int], None] | None = None,
) -> IngestResult:
    """Parse, classify, verify and store one log. `measure_memory` turns on tracemalloc
    (about 2x slower) to record the peak Python heap on the ingest row."""
    fmt = fmt or detect_format(path)
    sha = file_sha256(path)
    if measure_memory:
        tracemalloc.start()
    try:
        return _ingest(factory, brand, path, fmt, sha, measure_memory, progress)
    except IntegrityError as exc:  # the unique (brand, file) index: a concurrent ingest won
        raise IngestError(
            f"{path.name} is being ingested for {brand.name} by another process; "
            "wait for it to finish (re-running afterwards replaces it)"
        ) from exc
    finally:
        if measure_memory and tracemalloc.is_tracing():
            tracemalloc.stop()  # also on failure: a worker must not keep tracing


def _ingest(
    factory: sessionmaker[Session],
    brand: Brand,
    path: Path,
    fmt: Format,
    sha: str,
    measure_memory: bool,
    progress: Callable[[int], None] | None,
) -> IngestResult:
    start = time.perf_counter()
    with factory() as s:
        old = s.scalar(
            select(CrawlIngest).where(
                CrawlIngest.brand_id == brand.id, CrawlIngest.file_sha256 == sha
            )
        )
        replaced = old is not None
        if old is not None:  # same file again: replace it, don't double-count
            s.execute(delete(CrawlEvent).where(CrawlEvent.ingest_id == old.id))
            s.delete(old)
            s.flush()
        ing = CrawlIngest(brand_id=brand.id, source=path.name, file_sha256=sha, fmt=fmt, stats={})
        s.add(ing)
        s.flush()
        ingest_id = ing.id

        lines = parsed = others = bot_hits = refs = 0
        first: datetime | None = None
        last: datetime | None = None
        by_bot: Counter[str] = Counter()
        by_verification: Counter[str] = Counter()
        by_product: Counter[str] = Counter()
        spoof_by_vendor: dict[str, list[int]] = {}  # vendor -> [spoofed, checkable hits]
        batch: list[dict[str, Any]] = []
        with open_log(path) as stream:
            for hit in iter_hits(stream, fmt):
                lines += 1
                if progress and lines % 100_000 == 0:
                    progress(lines)
                if hit is None:
                    continue
                parsed += 1
                first = hit.ts if first is None or hit.ts < first else first
                last = hit.ts if last is None or hit.ts > last else last
                bot = bots.classify_ua(hit.user_agent)
                if bot is not None:
                    verification = bots.verify(bot.name, hit.ip)
                    bot_hits += 1
                    by_bot[bot.name] += 1
                    by_verification[verification] += 1
                    if bot.ranges:
                        sv = spoof_by_vendor.setdefault(bot.vendor, [0, 0])
                        sv[0] += verification == "spoofed"
                        sv[1] += 1
                    batch.append(
                        {
                            "ingest_id": ingest_id, "brand_id": brand.id, "ts": hit.ts,
                            "kind": "bot", "bot": bot.name, "vendor": bot.vendor,
                            "category": bot.category, "verification": verification,
                            "product": None, "ip": hit.ip[:45], "method": hit.method[:8],
                            "path": clean_path(hit.path), "status": hit.status, "bytes": hit.bytes,
                        }
                    )  # fmt: skip
                else:
                    ref = bots.ai_referral(hit.referrer, hit.path)
                    if ref is None:
                        others += 1
                        continue
                    refs += 1
                    by_product[ref[0]] += 1
                    batch.append(
                        {
                            "ingest_id": ingest_id, "brand_id": brand.id, "ts": hit.ts,
                            "kind": "referral", "bot": None, "vendor": None, "category": None,
                            "verification": None, "product": ref[0], "ip": hit.ip[:45],
                            "method": hit.method[:8], "path": clean_path(hit.path),
                            "status": hit.status, "bytes": hit.bytes,
                        }
                    )  # fmt: skip
                if len(batch) >= BATCH:
                    s.execute(EVENTS.insert(), batch)
                    batch = []
        if batch:
            s.execute(EVENTS.insert(), batch)
        seconds = time.perf_counter() - start
        peak = tracemalloc.get_traced_memory()[1] / 1e6 if measure_memory else None
        stats: dict[str, Any] = {
            "by_bot": dict(by_bot.most_common()),
            "by_verification": dict(by_verification),
            "by_product": dict(by_product.most_common()),
            "bots_catalog_checked": bots.catalog().checked,
            "warnings": [
                f"{v}: {sp} of {n} hits come from outside its published IP ranges. If the "
                "server sits behind a CDN or proxy, the log may hold the proxy's address "
                "instead of the client's (log X-Forwarded-For / CF-Connecting-IP)."
                for v, (sp, n) in sorted(spoof_by_vendor.items())
                if n >= PROXY_MIN_HITS and sp / n > PROXY_SUSPECT
            ],
        }
        # Metrics sum every ingest of the brand, so two files covering the same hours (a
        # server log and a CDN export of the same traffic) would double-count. Flag it.
        if first is not None and last is not None:
            stats["overlaps"] = list(
                s.scalars(
                    select(CrawlIngest.id).where(
                        CrawlIngest.brand_id == brand.id,
                        CrawlIngest.id != ingest_id,
                        CrawlIngest.first_ts <= last,
                        CrawlIngest.last_ts >= first,
                    )
                )
            )
        done = s.get(CrawlIngest, ingest_id)
        assert done is not None
        ing = done
        ing.lines, ing.parsed, ing.skipped = lines, parsed, lines - parsed
        ing.other_hits, ing.bot_hits, ing.referral_hits = others, bot_hits, refs
        ing.first_ts, ing.last_ts = first, last
        ing.seconds, ing.peak_mb, ing.stats = round(seconds, 3), peak, stats
        s.commit()
    if lines and parsed / lines < 0.5:
        log.warning("%s: only %d of %d lines parsed as %s", path.name, parsed, lines, fmt)
    return IngestResult(
        ingest_id, lines, parsed, lines - parsed, others, bot_hits, refs,
        seconds, peak, replaced, stats,
    )  # fmt: skip
