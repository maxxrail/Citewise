"""Crawler-analytics metrics for one brand (the `crawl report`).

Window: all events for the brand, or the last `days` days of the newest event (logs are
historical, so "the last 30 days" means relative to the log, not to the clock).

Crawl metrics count bot hits whose claim is believable (verified or unverified); spoofed
hits are reported on their own and never inflate "how much does GPTBot crawl us".
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from citewise.models.brand import Brand
from citewise.models.collect import Answer, Citation, Run
from citewise.models.crawl import CrawlEvent

SESSION_GAP = timedelta(minutes=30)
TRUSTED = ("verified", "unverified")


def _utc(ts: datetime) -> datetime:
    return ts if ts.tzinfo else ts.replace(tzinfo=UTC)


@dataclass
class CrawlReport:
    brand: str
    window: tuple[str, str] | None
    bot_hits: int = 0
    by_category: dict[str, int] = field(default_factory=dict)
    by_bot: list[dict[str, Any]] = field(
        default_factory=list
    )  # bot, vendor, category, hits, verified...
    by_bot_day: list[dict[str, Any]] = field(default_factory=list)
    top_paths: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)  # 4xx/5xx served to bots
    error_paths: list[dict[str, Any]] = field(default_factory=list)
    spoofed: list[dict[str, Any]] = field(default_factory=list)  # bot, ip, hits
    crawled_not_cited: list[dict[str, Any]] = field(default_factory=list)
    cited_rarely_crawled: list[dict[str, Any]] = field(default_factory=list)
    cited_paths: int = 0
    domain_only_citations: int = 0  # cited by domain only (e.g. Gemini redirects): page unknown
    referral_sessions: int = 0
    referrals_by_product: dict[str, int] = field(default_factory=dict)
    referral_landing: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        from dataclasses import asdict

        return asdict(self)


def _window(s: Session, brand_id: int, days: int | None) -> tuple[datetime, datetime] | None:
    lo, hi = s.execute(
        select(func.min(CrawlEvent.ts), func.max(CrawlEvent.ts)).where(
            CrawlEvent.brand_id == brand_id
        )
    ).one()
    if hi is None:
        return None
    hi = _utc(hi)
    lo = _utc(lo)
    if days:  # whole UTC days: the last N calendar days of the log, newest day included
        start = datetime.combine(hi.date() - timedelta(days=days - 1), datetime.min.time(), UTC)
        lo = max(lo, start)
    return lo, hi


def site_path(url: str, domain: str) -> str | None:
    """'/pricing' for a URL on the brand's domain or a subdomain of it, else None."""
    parts = urlsplit(url if "://" in url else "https://" + url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    d = domain.lower().removeprefix("www.")
    if host != d and not host.endswith("." + d):
        return None
    p = parts.path or "/"
    return p.rstrip("/") or "/"


def _norm(path: str) -> str:
    return path.rstrip("/") or "/"


# Not content: robots/sitemaps, static assets, admin and probe URLs. They are crawled a
# lot and never cited, which says nothing about content opportunities.
_NOT_CONTENT = re.compile(
    r"^/(?:robots\.txt|sitemap[^/]*\.xml|favicon\.ico|wp-[^/]*|\.well-known/.*)$"
    r"|\.(?:js|css|map|ico|png|jpe?g|gif|webp|avif|svg|woff2?|ttf|xml|txt|json|pdf|zip)$",
    re.IGNORECASE,
)


def is_content_path(path: str) -> bool:
    return not _NOT_CONTENT.search(path)


def _day(s: Session) -> Any:
    """Calendar day in UTC on both backends. On Postgres date(timestamptz) uses the
    session's TimeZone (a native Windows install defaults to local time), so convert first;
    SQLite stores UTC wall clock already."""
    if s.get_bind().dialect.name == "postgresql":
        return func.date(func.timezone("UTC", CrawlEvent.ts))
    return func.date(CrawlEvent.ts)


def build_report(
    s: Session, brand: Brand, *, days: int | None = None, top: int = 10
) -> CrawlReport:
    win = _window(s, brand.id, days)
    rep = CrawlReport(brand.name, None if win is None else (win[0].isoformat(), win[1].isoformat()))
    if win is None:
        return rep
    lo, hi = win
    base = [CrawlEvent.brand_id == brand.id, CrawlEvent.ts >= lo, CrawlEvent.ts <= hi]
    bot = [*base, CrawlEvent.kind == "bot"]
    trusted = [*bot, CrawlEvent.verification.in_(TRUSTED)]

    # Per bot, with verification split.
    rows = s.execute(
        select(
            CrawlEvent.bot,
            CrawlEvent.vendor,
            CrawlEvent.category,
            CrawlEvent.verification,
            func.count(),
        )
        .where(*bot)
        .group_by(CrawlEvent.bot, CrawlEvent.vendor, CrawlEvent.category, CrawlEvent.verification)
    ).all()
    per: dict[str, dict[str, Any]] = {}
    for name, vendor, category, ver, n in rows:
        name = name or "?"
        d = per.setdefault(name, {"bot": name, "vendor": vendor, "category": category, "hits": 0,
                                  "verified": 0, "unverified": 0, "spoofed": 0})  # fmt: skip
        d[ver or "unverified"] += n
        d["hits"] += n
    rep.by_bot = sorted(per.values(), key=lambda d: -d["hits"])
    rep.bot_hits = sum(d["hits"] - d["spoofed"] for d in per.values())
    cats: Counter[str] = Counter()
    for d in per.values():
        cats[d["category"]] += d["hits"] - d["spoofed"]
    rep.by_category = dict(cats.most_common())

    day = _day(s)
    rep.by_bot_day = [
        {"day": str(d), "bot": b, "hits": n}
        for d, b, n in s.execute(
            select(day, CrawlEvent.bot, func.count())
            .where(*trusted)
            .group_by(day, CrawlEvent.bot)
            .order_by(day, CrawlEvent.bot)
        ).all()
    ]
    rep.top_paths = [
        {"path": p, "hits": n, "bots": b}
        for p, n, b in s.execute(
            select(CrawlEvent.path, func.count(), func.count(func.distinct(CrawlEvent.bot)))
            .where(*trusted)
            .group_by(CrawlEvent.path)
            .order_by(func.count().desc(), CrawlEvent.path)
            .limit(top)
        ).all()
    ]  # fmt: skip

    # Errors served to bots: by bot and status class, plus the worst paths.
    err = [*trusted, CrawlEvent.status >= 400]
    by: dict[str, Counter[str]] = defaultdict(Counter)
    for b, status, n in s.execute(
        select(CrawlEvent.bot, CrawlEvent.status, func.count())
        .where(*err)
        .group_by(CrawlEvent.bot, CrawlEvent.status)
    ).all():
        by[b or "?"][f"{status // 100}xx"] += n
    totals = {d["bot"]: d["hits"] - d["spoofed"] for d in per.values()}
    rep.errors = sorted(
        ({"bot": b, "4xx": c.get("4xx", 0), "5xx": c.get("5xx", 0),
          "error_rate": round((c.get("4xx", 0) + c.get("5xx", 0)) / max(1, totals.get(b, 0)), 4)}
         for b, c in by.items()),
        key=lambda d: -(d["4xx"] + d["5xx"]),
    )  # fmt: skip
    rep.error_paths = [
        {"path": p, "status": st, "hits": n}
        for p, st, n in s.execute(
            select(CrawlEvent.path, CrawlEvent.status, func.count()).where(*err)
            .group_by(CrawlEvent.path, CrawlEvent.status).order_by(func.count().desc()).limit(top)
        ).all()
    ]  # fmt: skip
    rep.spoofed = [
        {"bot": b, "ip": ip, "hits": n}
        for b, ip, n in s.execute(
            select(CrawlEvent.bot, CrawlEvent.ip, func.count())
            .where(*bot, CrawlEvent.verification == "spoofed")
            .group_by(CrawlEvent.bot, CrawlEvent.ip).order_by(func.count().desc()).limit(top)
        ).all()
    ]  # fmt: skip

    _crawl_vs_citations(s, brand, rep, trusted, top)
    _referrals(s, rep, [*base, CrawlEvent.kind == "referral"], top)
    return rep


def _crawl_vs_citations(
    s: Session, brand: Brand, rep: CrawlReport, trusted: list[Any], top: int
) -> None:
    """Join crawled paths to the citations the answer engines gave for this brand's domain
    (Module 2). A page crawled a lot but never cited is a content opportunity; a page cited
    but rarely crawled may be served from a stale copy."""
    # Pages actually served (status < 400): a 404 that is crawled and never cited is a
    # broken link, already reported under errors, not a content opportunity.
    crawled: Counter[str] = Counter()
    for p, n in s.execute(
        select(CrawlEvent.path, func.count())
        .where(*trusted, CrawlEvent.status < 400)
        .group_by(CrawlEvent.path)
    ).all():
        if is_content_path(p):
            crawled[_norm(p)] += n
    cited: Counter[str] = Counter()
    d = brand.domain.lower().removeprefix("www.")
    rows = s.execute(
        select(Citation.normalized_url, Citation.domain)
        .join(Answer, Answer.id == Citation.answer_id)
        .join(Run, Run.id == Answer.run_id)
        .where(Run.brand_id == brand.id)
    ).yield_per(5_000)
    for url, domain in rows:
        path = site_path(url, brand.domain)
        if path is not None:
            cited[path] += 1
        elif (domain or "").lower().removeprefix("www.") in (d,) or (domain or "").endswith(
            "." + d
        ):
            # Gemini cites through a grounding redirect (vertexaisearch.cloud.google.com/...)
            # whose real target is only known by domain: a site citation of unknown page.
            rep.domain_only_citations += 1
    rep.cited_paths = len(cited)
    rep.crawled_not_cited = [
        {"path": p, "crawls": n} for p, n in crawled.most_common() if p not in cited
    ][:top]
    rarely = max(1, int(0.1 * (sum(crawled.values()) / max(1, len(crawled)))))  # <= 10% of avg
    rarely_crawled = sorted(
        (p for p in cited if crawled.get(p, 0) <= rarely),
        key=lambda p: (-cited[p], crawled.get(p, 0), p),
    )
    rep.cited_rarely_crawled = [
        {"path": p, "citations": cited[p], "crawls": crawled.get(p, 0)}
        for p in rarely_crawled[:top]
    ]


def _referrals(s: Session, rep: CrawlReport, where: list[Any], top: int) -> None:
    """Sessions: same IP + same AI product with no gap over 30 minutes is one visit; the
    landing page is its first hit (later page views carry an internal Referer, so they
    were never stored as referral events anyway).

    The database sorts by (ip, product, ts) and rows are streamed, so only the previous
    row is held: memory is O(1) in referral volume (plus the landing-page counter)."""
    sessions = 0
    by_product: Counter[str] = Counter()
    landing: Counter[str] = Counter()
    prev_key: tuple[str, str | None] | None = None
    prev_t: datetime | None = None
    for ip, product, ts, path in s.execute(
        select(CrawlEvent.ip, CrawlEvent.product, CrawlEvent.ts, CrawlEvent.path)
        .where(*where).order_by(CrawlEvent.ip, CrawlEvent.product, CrawlEvent.ts)
    ).yield_per(5_000):  # fmt: skip
        key = (ip, product)
        t = _utc(ts)
        same_visit = key == prev_key and prev_t is not None and t - prev_t <= SESSION_GAP
        prev_key, prev_t = key, t
        if same_visit:
            continue
        sessions += 1
        by_product[product or "?"] += 1
        landing[_norm(path)] += 1
    rep.referral_sessions = sessions
    rep.referrals_by_product = dict(by_product.most_common())
    rep.referral_landing = [{"path": p, "sessions": n} for p, n in landing.most_common(top)]
