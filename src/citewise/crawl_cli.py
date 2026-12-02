"""`citewise crawl ...`: AI crawler analytics (Module 7)."""

from __future__ import annotations

import json
from pathlib import Path

import typer

from citewise.panel_cli import _fail

crawl_app = typer.Typer(
    help="AI crawler analytics: ingest logs, report, robots.txt.", no_args_is_help=True
)


@crawl_app.command()
def ingest(
    brand: str = typer.Argument(..., help="Brand name or id."),
    log: Path = typer.Argument(
        ..., exists=True, dir_okay=False, help="Access log (.log/.gz) or CDN CSV."
    ),
    fmt: str | None = typer.Option(None, "--format", help="combined or csv (default: detect)."),
    measure_memory: bool = typer.Option(
        False, help="Track peak Python heap with tracemalloc (about 2x slower)."
    ),
) -> None:
    """Stream a log into crawl_events: AI bots (verified/unverified/spoofed) and AI referrals."""
    from citewise.core.db import get_sessionmaker, session_scope
    from citewise.services.crawl.ingest import IngestError, ingest_file
    from citewise.services.panel.common import BrandNotFoundError, resolve_brand

    if fmt not in (None, "combined", "csv"):
        _fail("--format must be combined or csv")
    try:
        with session_scope() as s:
            b = resolve_brand(s, brand)
            s.expunge(b)
    except BrandNotFoundError as exc:
        _fail(str(exc))
    try:
        r = ingest_file(
            get_sessionmaker(), b, log, fmt=fmt, measure_memory=measure_memory,  # type: ignore[arg-type]
            progress=lambda n: typer.echo(f"  {n:,} lines...", err=True),
        )  # fmt: skip
    except (IngestError, ValueError, OSError) as exc:  # bad CSV header, unreadable file...
        _fail(str(exc))
    typer.echo(
        f"{b.name}: {r.lines:,} lines in {r.seconds:.1f}s ({r.lines_per_s:,.0f} lines/s)"
        + (f", peak heap {r.peak_mb:.1f} MB" if r.peak_mb is not None else "")
        + (" (replaced the earlier ingest of this file)" if r.replaced else "")
    )
    typer.echo(
        f"  parsed {r.parsed:,}, skipped {r.skipped:,} | AI bot hits {r.bot_hits:,}, "
        f"AI referrals {r.referral_hits:,}, other {r.other_hits:,}"
    )
    typer.echo(f"  verification: {r.stats['by_verification']}")
    for w in r.stats.get("warnings", []):
        typer.echo(f"  WARNING: {w}", err=True)
    if r.stats.get("overlaps"):
        typer.echo(
            f"  WARNING: this log's time window overlaps ingest(s) {r.stats['overlaps']}; the "
            "report sums all ingests, so shared hours are counted twice.",
            err=True,
        )


def _safe(v: object, limit: int = 120) -> str:
    """Log-derived values are untrusted: escape control characters (a path containing
    ESC [ sequences must not drive the terminal) and cap the width."""
    text = str(v)
    if not text.isprintable():
        text = text.encode("unicode_escape").decode("ascii")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _table(rows: list[dict], cols: list[str], title: str) -> None:  # type: ignore[type-arg]
    typer.echo(f"\n{title}")
    if not rows:
        typer.echo("  (none)")
        return
    cells = [{c: _safe(r.get(c, "")) for c in cols} for r in rows]
    widths = {c: max(len(c), *(len(x[c]) for x in cells)) for c in cols}
    typer.echo("  " + "  ".join(c.ljust(widths[c]) for c in cols))
    for x in cells:
        typer.echo("  " + "  ".join(x[c].ljust(widths[c]) for c in cols))


@crawl_app.command()
def report(
    brand: str = typer.Argument(..., help="Brand name or id."),
    days: int | None = typer.Option(None, min=1, help="Only the last N days of the log."),
    top: int = typer.Option(10, min=1, help="Rows per list."),
    as_json: bool = typer.Option(False, "--json", help="Print JSON instead of tables."),
) -> None:
    """Crawl volume by bot/day, top crawled paths, errors served to bots, spoofed bots,
    crawled-vs-cited pages and AI referral sessions by landing page."""
    from citewise.core.db import session_scope
    from citewise.services.crawl.metrics import build_report
    from citewise.services.panel.common import BrandNotFoundError, resolve_brand

    try:
        with session_scope() as s:
            rep = build_report(s, resolve_brand(s, brand), days=days, top=top)
    except BrandNotFoundError as exc:
        _fail(str(exc))
    if as_json:
        typer.echo(json.dumps(rep.as_dict(), indent=2, default=str))
        return
    if rep.window is None:
        typer.echo(
            f"{rep.brand}: no crawl data. Run `citewise crawl ingest {rep.brand} <log>` first."
        )
        return
    typer.echo(f"{rep.brand}: {rep.window[0][:10]} to {rep.window[1][:10]}")
    typer.echo(
        f"AI bot hits (verified + unverified): {rep.bot_hits:,}   by category: {rep.by_category}"
    )
    _table(
        rep.by_bot[:top],
        ["bot", "vendor", "category", "hits", "verified", "unverified", "spoofed"],
        "Bots",
    )
    days_seen = sorted({r["day"] for r in rep.by_bot_day})
    top_bots = [d["bot"] for d in rep.by_bot[:6] if d["hits"] > d["spoofed"]]
    per_day = {(r["day"], r["bot"]): r["hits"] for r in rep.by_bot_day}
    grid = [{"day": d, **{b: per_day.get((d, b), 0) for b in top_bots}} for d in days_seen]
    _table(grid, ["day", *top_bots], "Crawl volume by day (top bots)")
    _table(rep.top_paths, ["path", "hits", "bots"], "Top crawled paths")
    _table(rep.errors, ["bot", "4xx", "5xx", "error_rate"], "Errors served to bots")
    _table(rep.error_paths, ["path", "status", "hits"], "Top error paths for bots")
    _table(
        rep.spoofed,
        ["bot", "ip", "hits"],
        "Spoofed bots (claimed UA, IP outside the vendor's published ranges)",
    )
    _table(
        rep.crawled_not_cited,
        ["path", "crawls"],
        f"Crawled but never cited ({rep.cited_paths} cited paths on this domain)",
    )
    _table(rep.cited_rarely_crawled, ["path", "citations", "crawls"], "Cited but rarely crawled")
    typer.echo(
        f"\nAI referral sessions: {rep.referral_sessions:,}   "
        f"by product: {rep.referrals_by_product}"
    )
    _table(rep.referral_landing, ["path", "sessions"], "AI referral sessions by landing page")


@crawl_app.command()
def robots(
    source: str = typer.Argument(..., help="robots.txt file path, or a URL (live mode fetch)."),
    paths: str = typer.Option("/", help="Comma list of paths to check."),
    bots: str | None = typer.Option(
        None, help="Comma list of tokens (default: every AI bot + robots-only tokens)."
    ),
) -> None:
    """Which AI bots a robots.txt allows or blocks, per path (RFC 9309 rules)."""
    from citewise.core.config import get_settings
    from citewise.services.crawl import bots as catalog
    from citewise.services.crawl import robots as rb

    if source.startswith(("http://", "https://")):
        if get_settings().is_mock:
            _fail("Fetching a URL needs CITEWISE_MODE=live; pass a saved robots.txt file instead.")
        import httpx

        resp = httpx.get(
            source, timeout=15, follow_redirects=True, headers={"User-Agent": "citewise"}
        )
        if resp.status_code >= 500:  # RFC 9309 2.3.1.4: unreachable -> assume full disallow
            text = "User-agent: *\nDisallow: /\n"
            typer.echo(f"{source}: HTTP {resp.status_code}, so crawlers must assume Disallow: /")
        elif resp.status_code >= 400:  # 2.3.1.3: unavailable -> crawlers may access anything
            text = ""
            typer.echo(
                f"{source}: HTTP {resp.status_code} (no robots.txt), so everything is allowed"
            )
        else:
            text = resp.text[: rb.MAX_BYTES]
    else:
        p = Path(source)
        if not p.exists():
            _fail(f"{p} not found")
        with p.open(encoding="utf-8-sig", errors="replace") as f:
            text = f.read(rb.MAX_BYTES)
    cat = catalog.catalog()
    tokens = (
        [t.strip() for t in bots.split(",") if t.strip()]
        if bots
        else list(dict.fromkeys([b.robots_token for b in cat.bots] + list(cat.robots_only)))
    )
    path_list = [p.strip() for p in paths.split(",") if p.strip()]
    if not path_list or not tokens:
        _fail("give at least one path (--paths) and one bot (--bots)")
    rows = rb.report(text, tokens, path_list)
    width = max(len(t) for t in tokens)
    cols = [max(len(p), 5) for p in path_list]
    head = "  ".join(p.ljust(w) for p, w in zip(path_list, cols, strict=True))
    typer.echo(f"{'bot'.ljust(width)}  {head}   (group)")
    for t in tokens:
        mine = [r for r in rows if r["token"] == t]
        marks = "  ".join(
            ("allow" if r["allowed"] else "BLOCK").ljust(w) for r, w in zip(mine, cols, strict=True)
        )
        typer.echo(f"{t.ljust(width)}  {marks}   ({mine[0]['group']})")


@crawl_app.command("refresh-ranges")
def refresh_ranges(
    keys: str | None = typer.Option(None, help="Comma list of snapshot keys (default: all)."),
) -> None:
    """Re-download the vendors' published bot IP ranges into ops/bot_ip_ranges/ (live)."""
    from citewise.core.config import get_settings
    from citewise.services.crawl import ranges

    if get_settings().is_mock:
        _fail("refresh-ranges downloads from the vendors: run with CITEWISE_MODE=live.")
    for k, v in ranges.refresh([k.strip() for k in keys.split(",")] if keys else None).items():
        typer.echo(f"{k:<22} {v}")
