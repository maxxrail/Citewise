"""Module 7: robots.txt (RFC 9309) and log parsers. Pure functions, no DB."""

from __future__ import annotations

import io
from datetime import UTC, datetime

import pytest

from citewise.services.crawl import robots
from citewise.services.crawl.parse import iter_hits, parse_combined_line

# ---------------------------------------------------------------- robots.txt


def allowed(txt: str, token: str, path: str) -> bool:
    return robots.is_allowed(robots.parse(txt), token, path)[0]


@pytest.mark.parametrize(
    ("txt", "path", "expect"),
    [
        # Longest (most specific) match wins (RFC 9309 2.2.2).
        ("User-agent: *\nAllow: /p\nDisallow: /", "/page", True),
        ("User-agent: *\nAllow: /folder\nDisallow: /folder", "/folder/page", True),  # tie: allow
        ("User-agent: *\nAllow: /page\nDisallow: /*.htm", "/page.htm", False),  # 6 > 5 octets
        ("User-agent: *\nAllow: /$\nDisallow: /", "/", True),
        ("User-agent: *\nAllow: /$\nDisallow: /", "/page.htm", False),
        ("User-agent: *\nDisallow: /private\nAllow: /private/public", "/private/public/x", True),
        ("User-agent: *\nDisallow: /private\nAllow: /private/public", "/private/secret", False),
    ],
)
def test_allow_disallow_precedence(txt: str, path: str, expect: bool) -> None:
    assert allowed(txt, "GPTBot", path) is expect


@pytest.mark.parametrize(
    ("rule", "path", "expect_blocked"),
    [
        ("/*.pdf$", "/files/report.pdf", True),
        ("/*.pdf$", "/files/report.pdf?dl=1", False),  # $ anchors the end
        ("/*.pdf", "/files/report.pdf?dl=1", True),
        ("/search*q=", "/search?lang=en&q=x", True),  # * spans '?', '&', '='
        ("/a*b*c", "/a-x-b-y-c-z", True),
        ("/a*b*c", "/a-x-c-y-b", False),
        ("*/admin", "/x/admin/y", True),
    ],
)
def test_wildcards(rule: str, path: str, expect_blocked: bool) -> None:
    assert allowed(f"User-agent: *\nDisallow: {rule}", "ClaudeBot", path) is not expect_blocked


def test_group_selection_is_by_product_token_case_insensitive() -> None:
    txt = """
    User-agent: *
    Disallow: /

    User-agent: gptbot
    Allow: /blog
    Disallow: /
    """
    assert allowed(txt, "GPTBot", "/blog/post")  # its own group, not *
    assert not allowed(txt, "GPTBot", "/pricing")
    assert not allowed(txt, "ClaudeBot", "/blog/post")  # falls back to *


def test_groups_for_the_same_agent_combine_and_agents_share_a_group() -> None:
    txt = """
    User-agent: ClaudeBot
    User-agent: PerplexityBot
    Disallow: /a

    User-agent: claudebot
    Disallow: /b
    """
    assert not allowed(txt, "ClaudeBot", "/a") and not allowed(txt, "ClaudeBot", "/b")
    assert not allowed(txt, "PerplexityBot", "/a") and allowed(txt, "PerplexityBot", "/b")


def test_edge_cases() -> None:
    assert allowed("User-agent: *\nDisallow:", "GPTBot", "/anything")  # empty disallow
    assert allowed("User-agent: *\nDisallow: /", "GPTBot", "/robots.txt")  # always allowed
    assert allowed("Disallow: /\nUser-agent: *\nAllow: /", "GPTBot", "/x")  # no group: ignored
    assert allowed("", "GPTBot", "/x")  # no file: allowed
    assert not allowed("User-agent: *  # all\nDisallow: /~joe  # comment", "x", "/%7Ejoe/a")
    assert allowed("User-agent: *\nDisallow: /a%2Fb", "x", "/a/b")  # %2F stays encoded


def test_report_names_the_deciding_rule_and_group() -> None:
    txt = "User-agent: GPTBot\nDisallow: /private\n\nUser-agent: *\nAllow: /"
    rows = robots.report(txt, ["GPTBot", "ClaudeBot"], ["/private/x", "/"])
    by = {(r["token"], r["path"]): r for r in rows}
    assert by[("GPTBot", "/private/x")]["allowed"] is False
    assert by[("GPTBot", "/private/x")]["rule"] == "Disallow: /private"
    assert by[("ClaudeBot", "/private/x")]["allowed"] is True
    assert by[("ClaudeBot", "/private/x")]["group"] == "*"


# ---------------------------------------------------------------- parsers

LINE = (
    '20.15.240.81 - - [10/Nov/2026:13:55:36 +0100] "GET /pricing?utm_source=chatgpt.com HTTP/1.1" '
    '200 2326 "https://chatgpt.com/" "Mozilla/5.0 (compatible; GPTBot/1.2; +https://openai.com/gptbot)"'
)


def test_combined_line_parses_with_timezone() -> None:
    hit = parse_combined_line(LINE)
    assert hit is not None
    assert hit.ts == datetime(2026, 11, 10, 12, 55, 36, tzinfo=UTC)
    assert (hit.ip, hit.method, hit.status, hit.bytes) == ("20.15.240.81", "GET", 200, 2326)
    assert hit.path == "/pricing?utm_source=chatgpt.com"
    assert hit.referrer == "https://chatgpt.com/" and "GPTBot" in hit.user_agent


@pytest.mark.parametrize(
    "line",
    [
        "",
        "garbage",
        '1.2.3.4 - - [99/Foo/2026:00:00:00 +0000] "GET / HTTP/1.1" 200 1 "-" "x"',
        "\x16\x03\x01\x02\x00\x01\x00",  # TLS handshake bytes on the HTTP port
    ],
)
def test_bad_lines_are_skipped_not_raised(line: str) -> None:
    assert parse_combined_line(line) is None


def test_common_log_format_without_referer_and_dash_bytes() -> None:
    hit = parse_combined_line('::1 - frank [01/Dec/2026:00:00:01 +0000] "HEAD / HTTP/1.0" 304 -')
    assert hit is not None and hit.bytes == 0 and hit.user_agent == "" and hit.ip == "::1"


def test_csv_cloudflare_and_vercel_columns() -> None:
    cf = io.StringIO(
        "EdgeStartTimestamp,ClientIP,ClientRequestMethod,ClientRequestURI,EdgeResponseStatus,"
        "EdgeResponseBytes,ClientRequestReferer,ClientRequestUserAgent\n"
        "1795000000000000000,52.230.152.1,GET,/docs,404,10,,ClaudeBot/1.0\n"
        "not-a-time,1.1.1.1,GET,/,200,1,,x\n"
    )
    hits = list(iter_hits(cf, "csv"))
    assert hits[0] is not None and hits[0].status == 404 and hits[0].path == "/docs"
    assert hits[0].ts.year == 2026 and hits[1] is None
    vercel = io.StringIO(
        "timestamp,ip,method,url,status,user_agent,referer\n"
        '2026-11-30T10:00:00Z,"9.9.9.9, 10.0.0.1",get,https://x.example/a?b=1,200,UA,https://perplexity.ai/\n'
    )
    [h] = list(iter_hits(vercel, "csv"))
    assert h is not None and h.ip == "9.9.9.9" and h.path == "/a?b=1" and h.method == "GET"


def test_csv_without_required_columns_fails_clearly() -> None:
    with pytest.raises(ValueError, match="missing"):
        list(iter_hits(io.StringIO("a,b\n1,2\n"), "csv"))
