"""Module 7: crawler analytics end to end on SQLite (no network, no Docker)."""

from __future__ import annotations

import importlib.util
import ipaddress
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker
from typer.testing import CliRunner

from citewise.cli import app
from citewise.core.config import REPO_ROOT
from citewise.models.brand import Brand
from citewise.models.collect import Answer, Citation, Run
from citewise.models.crawl import CrawlEvent, CrawlIngest
from citewise.services.crawl import bots, ranges
from citewise.services.crawl.ingest import ingest_file
from citewise.services.crawl.metrics import build_report, site_path

runner = CliRunner()
CHROME = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
)


def _ip_in(key: str) -> str:
    rs = bots.ranges(key)
    assert rs is not None
    start = rs.v4[0][0]
    return str(ipaddress.ip_address(start))  # a /32 range has only its start address


GPTBOT = bots.catalog().by_name("GPTBot").example
OPENAI_IP = _ip_in("openai-gptbot")


def line(ip: str, ts: datetime, path: str, ua: str, status: int = 200, ref: str = "-") -> str:
    stamp = ts.strftime("%d/%b/%Y:%H:%M:%S +0000")
    return f'{ip} - - [{stamp}] "GET {path} HTTP/1.1" {status} 512 "{ref}" "{ua}"\n'


T0 = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


@pytest.fixture
def brand(session_factory: sessionmaker[Session]) -> Brand:
    with session_factory() as s:
        b = Brand(name="Stridelab", domain="stridelab.example", category="running shoes")
        s.add(b)
        s.commit()
        s.expunge(b)
        return b


def _write(tmp_path: Path, name: str, lines: list[str]) -> Path:
    p = tmp_path / name
    p.write_text("".join(lines), encoding="utf-8")
    return p


def _events(factory: sessionmaker[Session]) -> list[CrawlEvent]:
    with factory() as s:
        return list(s.scalars(select(CrawlEvent).order_by(CrawlEvent.id)))


# ---------------------------------------------------------------- verification (acceptance)


def test_spoofed_gptbot_is_labelled_spoofed(
    session_factory: sessionmaker[Session], brand: Brand, tmp_path: Path
) -> None:
    """Acceptance: a GPTBot user agent from an IP outside OpenAI's published ranges."""
    log = _write(tmp_path, "a.log", [
        line(OPENAI_IP, T0, "/pricing", GPTBOT),                       # real GPTBot
        line("8.8.8.8", T0, "/pricing", GPTBOT),                       # spoofed GPTBot
        line("8.8.4.4", T0, "/", bots.catalog().by_name("Bytespider").example),  # no ranges
        line("1.2.3.4", T0, "/", CHROME),                              # a person: not stored
        line("garbage line", T0, "/", CHROME)[:12] + "\n",             # unparseable
    ])  # fmt: skip
    r = ingest_file(session_factory, brand, log)
    assert (r.lines, r.parsed, r.skipped, r.bot_hits, r.other_hits) == (5, 4, 1, 3, 1)
    ev = {(e.ip, e.bot): e.verification for e in _events(session_factory)}
    assert ev[(OPENAI_IP, "GPTBot")] == "verified"
    assert ev[("8.8.8.8", "GPTBot")] == "spoofed"
    assert ev[("8.8.4.4", "Bytespider")] == "unverified"


def test_every_catalog_bot_classifies_from_its_documented_user_agent() -> None:
    cat = bots.catalog()
    assert cat.checked and len(cat.bots) >= 20
    for b in cat.bots:
        got = bots.classify_ua(b.example)
        assert got is not None and got.name == b.name, (b.name, got)
        assert b.category in ("training", "search", "user", "other")
        if b.ranges:
            assert bots.ranges(b.ranges) is not None, f"missing snapshot for {b.ranges}"
    assert bots.classify_ua(CHROME) is None
    assert bots.classify_ua("Mozilla/5.0 (compatible; Googlebot/2.1)") is None  # not an AI bot
    assert bots.classify_ua("... Applebot-Extended ...") is None  # robots token, never a UA


def test_range_extraction_handles_vendor_formats() -> None:
    google = (
        '{"creationTime":"x","prefixes":[{"ipv4Prefix":"192.178.4.0/27"},'
        '{"ipv6Prefix":"2001:4860:4801:10::/64"}]}'
    )
    amazon_html = '<pre>{"prefixes":[{"ipv4Prefix":"3.81.245.78"},{"ipv4Prefix":"bad"}]}</pre>'
    assert ranges.extract_cidrs(google) == ["192.178.4.0/27", "2001:4860:4801:10::/64"]
    assert ranges.extract_cidrs(amazon_html) == ["3.81.245.78/32"]  # bare IP -> /32


def test_ipv6_and_range_edges(tmp_path: Path) -> None:
    (tmp_path / "t.json").write_text(
        '{"data": {"cidrs": ["10.0.0.0/30", "10.0.0.4/30", "2001:db8::/126"]}}'
    )
    rs = bots.load_ranges("t", tmp_path)
    assert rs.v4 == ([167772160], [167772167])  # adjacent /30s merged into one interval
    assert (
        rs.contains("10.0.0.7") and not rs.contains("10.0.0.8") and not rs.contains("9.255.255.255")
    )
    assert rs.contains("2001:db8::3") and not rs.contains("2001:db8::4") and not rs.contains("junk")


# ---------------------------------------------------------------- ingest behaviour


def test_reingesting_the_same_file_replaces_it(
    session_factory: sessionmaker[Session], brand: Brand, tmp_path: Path
) -> None:
    log = _write(tmp_path, "a.log", [line(OPENAI_IP, T0, "/x", GPTBOT)] * 3)
    first = ingest_file(session_factory, brand, log)
    again = ingest_file(session_factory, brand, log)
    assert not first.replaced and again.replaced
    with session_factory() as s:
        assert s.scalar(select(func.count()).select_from(CrawlIngest)) == 1
        assert s.scalar(select(func.count()).select_from(CrawlEvent)) == 3


def test_overlapping_logs_are_flagged(
    session_factory: sessionmaker[Session], brand: Brand, tmp_path: Path
) -> None:
    a = _write(
        tmp_path,
        "a.log",
        [line(OPENAI_IP, T0 + timedelta(hours=h), "/x", GPTBOT) for h in range(5)],
    )
    b = _write(
        tmp_path,
        "b.log",
        [line(OPENAI_IP, T0 + timedelta(hours=h), "/y", GPTBOT) for h in range(3, 8)],
    )
    c = _write(tmp_path, "c.log", [line(OPENAI_IP, T0 + timedelta(days=3), "/z", GPTBOT)])
    ra = ingest_file(session_factory, brand, a)
    assert ingest_file(session_factory, brand, b).stats["overlaps"] == [ra.ingest_id]
    assert ingest_file(session_factory, brand, c).stats["overlaps"] == []


def test_ai_referrals_by_referrer_or_utm_and_query_stripped_paths(
    session_factory: sessionmaker[Session], brand: Brand, tmp_path: Path
) -> None:
    log = _write(tmp_path, "r.log", [
        line("5.5.5.5", T0, "/pricing", CHROME, ref="https://chatgpt.com/"),
        line("6.6.6.6", T0, "/faq?utm_source=chatgpt.com&x=1", CHROME),
        line("7.7.7.7", T0, "/", CHROME, ref="https://www.perplexity.ai/search?q=shoes"),
        line("8.8.8.8", T0, "/", CHROME, ref="https://www.google.com/"),  # not AI
    ])  # fmt: skip
    r = ingest_file(session_factory, brand, log)
    assert r.referral_hits == 3 and r.stats["by_product"] == {"ChatGPT": 2, "Perplexity": 1}
    paths = sorted(e.path for e in _events(session_factory))
    assert paths == ["/", "/faq", "/pricing"]


def test_memory_stays_bounded_as_the_log_grows(
    session_factory: sessionmaker[Session], brand: Brand, tmp_path: Path
) -> None:
    """How the < 60 s / bounded-memory acceptance is measured (see PROGRESS): the peak
    Python heap (tracemalloc) must not grow with file size. 5x the lines, ~same peak."""
    gen = _gen_module()
    peaks = []
    for n in (10_000, 50_000):
        out = tmp_path / f"g{n}.log"
        gen.write_combined(gen.Gen(7, T0, 3).lines(n), out)
        r = ingest_file(session_factory, brand, out, measure_memory=True)
        assert r.parsed == n
        peaks.append(r.peak_mb or 0.0)
    assert peaks[1] < peaks[0] * 1.5 + 2, peaks
    assert peaks[1] < 40, peaks


def _gen_module() -> Any:
    spec = importlib.util.spec_from_file_location("gen_logs", REPO_ROOT / "scripts" / "gen_logs.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["gen_logs"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_generator_is_deterministic_and_has_every_traffic_type(tmp_path: Path) -> None:
    gen = _gen_module()
    a, b = tmp_path / "a.log", tmp_path / "b.log"
    gen.write_combined(gen.Gen(1, T0, 2).lines(5_000), a)
    gen.write_combined(gen.Gen(1, T0, 2).lines(5_000), b)
    assert a.read_bytes() == b.read_bytes()
    csv_out = tmp_path / "c.csv"
    gen.write_csv(gen.Gen(1, T0, 2).lines(200), csv_out)
    assert csv_out.read_text(encoding="utf-8").startswith("EdgeStartTimestamp,ClientIP")


# ---------------------------------------------------------------- metrics


def _add_citations(factory: sessionmaker[Session], brand_id: int, urls: list[str]) -> None:
    with factory() as s:
        run = Run(
            brand_id=brand_id,
            engines=["openai"],
            models={},
            prompt_ids=[],
            max_cost_usd=1.0,
            mode="mock",
        )
        s.add(run)
        s.flush()
        ans = Answer(run_id=run.id, engine="openai", model="m", cache_key="k")
        s.add(ans)
        s.flush()
        for i, u in enumerate(urls, 1):
            s.add(Citation(answer_id=ans.id, position=i, url=u, normalized_url=u, domain="x"))
        s.commit()


def test_report_metrics(
    session_factory: sessionmaker[Session], brand: Brand, tmp_path: Path
) -> None:
    claude = bots.catalog().by_name("ClaudeBot").example
    anth = _ip_in("anthropic")
    lines = (
        [line(OPENAI_IP, T0 + timedelta(minutes=i), "/guides/wide-feet", GPTBOT) for i in range(6)]
        + [line(anth, T0, "/old-page", claude, status=404), line(anth, T0, "/", claude, status=503)]
        + [line(anth, T0, "/about", claude), line(anth, T0, "/robots.txt", claude),
           line(anth, T0, "/static/app.js", claude)]
        + [line("9.9.9.9", T0, "/secret", GPTBOT)] * 4  # spoofed: never counted as crawl
        # One person from ChatGPT: two hits 10 min apart = one session; then 2 hours later.
        + [line("5.5.5.5", T0, "/pricing", CHROME, ref="https://chatgpt.com/"),
           line("5.5.5.5", T0 + timedelta(minutes=10), "/faq", CHROME, ref="https://chatgpt.com/"),
           line("5.5.5.5", T0 + timedelta(hours=2), "/faq", CHROME, ref="https://chatgpt.com/")]
    )  # fmt: skip
    ingest_file(session_factory, brand, _write(tmp_path, "m.log", lines))
    _add_citations(session_factory, brand.id, [
        "https://stridelab.example/pricing", "https://www.stridelab.example/pricing/",
        "https://blog.stridelab.example/guides/wide-feet", "https://hoka.com/x",
    ])  # fmt: skip
    with session_factory() as s:
        rep = build_report(s, s.get(Brand, brand.id))  # type: ignore[arg-type]
    by = {d["bot"]: d for d in rep.by_bot}
    assert by["GPTBot"]["verified"] == 6 and by["GPTBot"]["spoofed"] == 4
    assert rep.bot_hits == 11  # 6 GPTBot + 5 ClaudeBot; spoofed excluded
    assert rep.top_paths[0] == {"path": "/guides/wide-feet", "hits": 6, "bots": 1}
    assert {(e["bot"], e["4xx"], e["5xx"]) for e in rep.errors} == {("ClaudeBot", 1, 1)}
    assert rep.spoofed == [{"bot": "GPTBot", "ip": "9.9.9.9", "hits": 4}]
    assert "/secret" not in {p["path"] for p in rep.top_paths}
    # Crawled vs cited: /guides/wide-feet is both; /pricing is cited (twice, www and
    # trailing slash normalised) but never crawled. Only pages actually served count as
    # "crawled, never cited": /about yes; the 404, the 503, robots.txt and a JS asset no.
    assert {d["path"] for d in rep.crawled_not_cited} == {"/about"}
    assert rep.cited_rarely_crawled[0] == {"path": "/pricing", "citations": 2, "crawls": 0}
    assert rep.cited_paths == 2
    assert rep.referral_sessions == 2 and rep.referrals_by_product == {"ChatGPT": 2}
    assert {d["path"]: d["sessions"] for d in rep.referral_landing} == {"/pricing": 1, "/faq": 1}


def test_site_path_matches_the_domain_and_subdomains_only() -> None:
    assert site_path("https://www.linear.app/pricing/", "linear.app") == "/pricing"
    assert site_path("https://docs.linear.app/a", "linear.app") == "/a"
    assert site_path("https://notlinear.app/a", "linear.app") is None
    assert site_path("linear.app", "linear.app") == "/"


def test_empty_brand_report(session_factory: sessionmaker[Session], brand: Brand) -> None:
    with session_factory() as s:
        rep = build_report(s, s.get(Brand, brand.id))  # type: ignore[arg-type]
    assert rep.window is None and rep.bot_hits == 0


# ---------------------------------------------------------------- CLI + API


def test_cli_ingest_report_and_robots(cli_db: str, tmp_path: Path) -> None:
    assert runner.invoke(app, ["seed"]).exit_code == 0
    log = _write(tmp_path, "a.log", [
        line(OPENAI_IP, T0, "/pricing", GPTBOT), line("8.8.8.8", T0, "/x", GPTBOT),
        line("5.5.5.5", T0, "/", CHROME, ref="https://claude.ai/"),
    ])  # fmt: skip
    r = runner.invoke(app, ["crawl", "ingest", "Stridelab", str(log)])
    assert r.exit_code == 0, r.output
    assert "'spoofed': 1" in r.output and "'verified': 1" in r.output
    r = runner.invoke(app, ["crawl", "report", "Stridelab"])
    assert r.exit_code == 0, r.output
    for section in ("Bots", "Crawl volume by day", "Top crawled paths", "Errors served to bots",
                    "Spoofed bots", "Crawled but never cited", "Cited but rarely crawled",
                    "AI referral sessions by landing page"):  # fmt: skip
        assert section in r.output, section
    robots_txt = tmp_path / "robots.txt"
    robots_txt.write_text("User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nAllow: /\n")
    r = runner.invoke(app, ["crawl", "robots", str(robots_txt), "--paths", "/,/pricing",
                            "--bots", "GPTBot,ClaudeBot,Google-Extended"])  # fmt: skip
    assert r.exit_code == 0, r.output
    rows = {ln.split()[0]: ln for ln in r.output.splitlines()[1:]}
    assert "BLOCK" in rows["GPTBot"] and "BLOCK" not in rows["ClaudeBot"]
    assert runner.invoke(app, ["crawl", "refresh-ranges"]).exit_code == 1  # mock: refuses


def test_api_report_and_ingests(
    client: Any, session_factory: sessionmaker[Session], brand: Brand, tmp_path: Path
) -> None:
    ingest_file(
        session_factory, brand, _write(tmp_path, "a.log", [line(OPENAI_IP, T0, "/x", GPTBOT)])
    )
    body = client.get(f"/brands/{brand.id}/crawl/report").json()
    assert body["bot_hits"] == 1 and body["by_bot"][0]["bot"] == "GPTBot"
    [ing] = client.get(f"/brands/{brand.id}/crawl/ingests").json()
    assert ing["lines"] == 1 and ing["bot_hits"] == 1
    assert client.get("/brands/999/crawl/report").status_code == 404


# ---------------------------------------------------------------- code-review fixes


def test_gzip_logs_and_junk_first_lines_are_detected_as_combined(
    session_factory: sessionmaker[Session], brand: Brand, tmp_path: Path
) -> None:
    import gzip

    body = "\n\x16\x03 junk handshake\n" + line(OPENAI_IP, T0, "/x", GPTBOT)
    gz = tmp_path / "access.log.gz"
    with gzip.open(gz, "wt", encoding="utf-8") as f:
        f.write(body)
    r = ingest_file(session_factory, brand, gz)
    assert r.bot_hits == 1 and r.skipped == 2


def test_escaped_quotes_in_referer_and_user_agent_keep_the_bot(
    session_factory: sessionmaker[Session], brand: Brand, tmp_path: Path
) -> None:
    stamp = T0.strftime("%d/%b/%Y:%H:%M:%S +0000")
    raw = [
        f'{OPENAI_IP} - - [{stamp}] "GET /a HTTP/1.1" 200 5 "https://x/?q=\\"a\\"" "{GPTBOT}"\n',
        f'{OPENAI_IP} - - [{stamp}] "GET /b HTTP/1.1" 200 5 "-" "say \\"hi\\" {GPTBOT}" rt=0.01\n',
    ]
    r = ingest_file(session_factory, brand, _write(tmp_path, "q.log", raw))
    assert r.bot_hits == 2 and r.other_hits == 0


def test_ip_forms_servers_log_verify_correctly() -> None:
    assert bots.verify("GPTBot", f"::ffff:{OPENAI_IP}") == "verified"  # dual-stack servers
    assert bots.verify("GPTBot", f"{OPENAI_IP}:443") == "verified"
    assert bots.verify("GPTBot", "not-an-ip") == "unverified"  # never "spoofed" on garbage
    assert bots.verify("GPTBot", "8.8.8.8") == "spoofed"


def test_all_spoofed_vendor_warns_about_a_proxy(
    session_factory: sessionmaker[Session], brand: Brand, tmp_path: Path
) -> None:
    proxy = [line("10.0.0.5", T0 + timedelta(seconds=i), "/x", GPTBOT) for i in range(60)]
    r = ingest_file(session_factory, brand, _write(tmp_path, "p.log", proxy))
    assert r.stats["warnings"] and "proxy" in r.stats["warnings"][0]


def test_csv_edge_cases(
    session_factory: sessionmaker[Session], brand: Brand, tmp_path: Path
) -> None:
    big = "/" + "a" * 200_000  # over the stdlib csv field limit
    p = tmp_path / "cdn.csv"
    p.write_text(
        "﻿timestamp,ip,path,status,user_agent\n"  # BOM from an Excel export
        f'2026-11-30T23:30:00-05:00,{OPENAI_IP},/late,200,"{GPTBOT}"\n'  # UA has commas
        f'1795000000000000,{OPENAI_IP},/micros,200,"{GPTBOT}"\n'  # epoch microseconds
        f'2026-11-30T10:00:00Z,{OPENAI_IP},{big},200,"{GPTBOT}"\n',
        encoding="utf-8",
    )
    r = ingest_file(session_factory, brand, p, fmt="csv")
    assert r.lines == 3 and r.bot_hits == 3
    ts = {e.path[:7]: e.ts for e in _events(session_factory)}
    late = ts["/late"] if ts["/late"].tzinfo else ts["/late"].replace(tzinfo=UTC)
    assert late == datetime(2026, 12, 1, 4, 30, tzinfo=UTC)  # converted to UTC, next day
    assert ts["/micros"].year == 2026


def test_overlong_lines_are_skipped_not_read_whole(
    session_factory: sessionmaker[Session], brand: Brand, tmp_path: Path
) -> None:
    raw = ["x" * 100_000 + "\n", line(OPENAI_IP, T0, "/x", GPTBOT)]
    r = ingest_file(session_factory, brand, _write(tmp_path, "long.log", raw))
    assert (r.lines, r.skipped, r.bot_hits) == (2, 1, 1)


def test_token_boundaries_and_bounded_lookup_keys() -> None:
    assert bots.classify_ua("ChatGPTBot/1.0") is None
    assert bots.classify_ua("my-anthropic-ai-scraper") is None
    assert bots.classify_ua("x" * 100_000 + " GPTBot/1.4") is None  # beyond the key cap
    assert bots.classify_ua("GPTBot/1.4 " + "x" * 100_000).name == "GPTBot"  # type: ignore[union-attr]


def test_tracemalloc_is_stopped_when_an_ingest_fails(
    session_factory: sessionmaker[Session], brand: Brand, tmp_path: Path
) -> None:
    import tracemalloc

    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        ingest_file(session_factory, brand, bad, fmt="csv", measure_memory=True)
    assert not tracemalloc.is_tracing()


def test_robots_wildcards_run_in_linear_time() -> None:
    import time

    from citewise.services.crawl import robots

    groups = robots.parse("User-agent: *\nDisallow: /" + "*a" * 12 + "*b")
    t = time.perf_counter()
    assert robots.is_allowed(groups, "GPTBot", "/" + "a" * 4_000)[0]  # no b: allowed
    assert time.perf_counter() - t < 0.5  # the regex version took > 25 s at 60 chars


def test_day_buckets_are_utc_on_postgres() -> None:
    from types import SimpleNamespace

    from sqlalchemy.dialects import postgresql

    from citewise.services.crawl.metrics import _day

    fake = SimpleNamespace(
        get_bind=lambda: SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    )
    sql = str(_day(fake).compile(dialect=postgresql.dialect()))  # type: ignore[arg-type]
    assert "timezone" in sql.lower()


def test_days_window_is_whole_calendar_days(
    session_factory: sessionmaker[Session], brand: Brand, tmp_path: Path
) -> None:
    raw = [line(OPENAI_IP, datetime(2026, 11, d, 12, tzinfo=UTC), "/x", GPTBOT) for d in (1, 9, 10)]
    ingest_file(session_factory, brand, _write(tmp_path, "w.log", raw))
    with session_factory() as s:
        rep = build_report(s, s.get(Brand, brand.id), days=2)  # type: ignore[arg-type]
    assert {r["day"] for r in rep.by_bot_day} == {"2026-11-09", "2026-11-10"}


def test_interleaved_referral_sessions_are_counted_per_visitor(
    session_factory: sessionmaker[Session], brand: Brand, tmp_path: Path
) -> None:
    ref = "https://chatgpt.com/"
    raw = [  # two people interleaved in time: one session each
        line("5.5.5.5", T0, "/a", CHROME, ref=ref),
        line("6.6.6.6", T0 + timedelta(minutes=1), "/b", CHROME, ref=ref),
        line("5.5.5.5", T0 + timedelta(minutes=2), "/c", CHROME, ref=ref),
        line("6.6.6.6", T0 + timedelta(minutes=3), "/d", CHROME, ref=ref),
    ]
    ingest_file(session_factory, brand, _write(tmp_path, "s.log", raw))
    with session_factory() as s:
        rep = build_report(s, s.get(Brand, brand.id))  # type: ignore[arg-type]
    assert rep.referral_sessions == 2
    assert {d["path"] for d in rep.referral_landing} == {"/a", "/b"}


def test_cli_escapes_control_characters_and_rejects_empty_paths(
    cli_db: str, tmp_path: Path
) -> None:
    assert runner.invoke(app, ["seed"]).exit_code == 0
    evil = "/x\x1b[31mred"
    log = _write(tmp_path, "e.log", [line(OPENAI_IP, T0, evil, GPTBOT)])
    assert runner.invoke(app, ["crawl", "ingest", "Stridelab", str(log)]).exit_code == 0
    out = runner.invoke(app, ["crawl", "report", "Stridelab"]).output
    assert "\x1b" not in out and "\\x1b" in out  # shown escaped, not interpreted
    robots_txt = tmp_path / "robots.txt"
    robots_txt.write_text("User-agent: *\nDisallow: /\n")
    r = runner.invoke(app, ["crawl", "robots", str(robots_txt), "--paths", ","])
    assert r.exit_code == 1
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n")
    r = runner.invoke(app, ["crawl", "ingest", "Stridelab", str(bad)])
    assert r.exit_code == 1 and "missing column" in r.output
