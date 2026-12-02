"""Vendor-published crawler IP ranges: sources and refresh.

The snapshot in `ops/bot_ip_ranges/<key>.json` is what verification uses (offline,
deterministic, reviewable in git). `citewise crawl refresh-ranges` re-downloads them from
the URLs below, all taken from the vendors' own documentation (checked 2026-12-01, see
data/bots.yaml for the doc links). Each snapshot stores the CIDRs extracted from the
vendor's document(s), sorted and de-duplicated:
{"_citewise": {"source": [urls], "fetched": UTC date, "count": n}, "data": {"cidrs": [...]}}.
Amazon's SearchBot list (amazonbot/searchbot-ip-addresses/) had no machine-readable
prefixes on 2026-12-01, so it isn't a source and Amzn-SearchBot is "unverified".

Formats seen: most vendors use {"prefixes": [{"ipv4Prefix"|"ipv6Prefix": cidr}]}; Amazon
publishes HTML pages with the same structure embedded and bare IPs (no /32); Common Crawl
adds extra keys. `extract_cidrs` handles all of them.
"""

from __future__ import annotations

import ipaddress
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from citewise.services.crawl.bots import RANGES_DIR, parse_prefixes

SOURCES: dict[str, list[str]] = {
    "openai-gptbot": ["https://openai.com/gptbot.json"],
    "openai-searchbot": ["https://openai.com/searchbot.json"],
    "openai-chatgpt-user": ["https://openai.com/chatgpt-user.json"],
    "openai-adsbot": ["https://openai.com/adsbot.json"],
    # Anthropic publishes one list for its crawlers without saying which prefix is which bot.
    "anthropic": ["https://claude.com/crawling/bots.json"],
    "perplexity-bot": ["https://www.perplexity.ai/perplexitybot.json"],
    "perplexity-user": ["https://www.perplexity.ai/perplexity-user.json"],
    "google-common": [
        "https://developers.google.com/static/crawling/ipranges/common-crawlers.json"
    ],
    "google-user-fetchers": [
        "https://developers.google.com/static/crawling/ipranges/user-triggered-fetchers.json",
        "https://developers.google.com/static/crawling/ipranges/user-triggered-fetchers-google.json",
    ],
    "google-agents": [
        "https://developers.google.com/static/crawling/ipranges/user-triggered-agents.json"
    ],
    "applebot": ["https://search.developer.apple.com/applebot.json"],
    "ccbot": ["https://index.commoncrawl.org/ccbot.json"],
    "duckassistbot": ["https://duckduckgo.com/duckassistbot.json"],
    "mistral-user": ["https://mistral.ai/mistralai-user-ips.json"],
    "mistral-index": ["https://mistral.ai/mistralai-index-ips.json"],
    "amazonbot": ["https://developer.amazon.com/amazonbot/ip-addresses/"],
    "amazon-user": ["https://developer.amazon.com/amazonbot/live-ip-addresses/"],
}

_PREFIX = re.compile(r'"ipv[46]Prefix"\s*:\s*"([0-9A-Fa-f:.]+(?:/\d{1,3})?)"')


def extract_cidrs(body: str) -> list[str]:
    """CIDRs from a vendor document: JSON in a known shape, or any text (an HTML page)
    containing "ipv4Prefix": "..." entries. Bare IPs become /32 or /128."""
    cidrs: list[str] = []
    try:
        doc: Any = json.loads(body)
        cidrs = parse_prefixes(doc)
    except (json.JSONDecodeError, AttributeError, TypeError):
        cidrs = []
    if not cidrs:
        cidrs = _PREFIX.findall(body)
    out = []
    for c in cidrs:
        try:
            out.append(str(ipaddress.ip_network(c.strip(), strict=False)))
        except ValueError:
            continue
    return sorted(set(out), key=lambda c: (":" in c, c))


def snapshot(key: str, bodies: dict[str, str], directory: Path = RANGES_DIR) -> int:
    cidrs = sorted({c for b in bodies.values() for c in extract_cidrs(b)})
    if not cidrs:
        raise ValueError(f"{key}: no IP prefixes found in {list(bodies)}")
    directory.mkdir(parents=True, exist_ok=True)
    doc = {
        "_citewise": {
            "source": list(bodies),
            "fetched": datetime.now(UTC).date().isoformat(),
            "count": len(cidrs),
        },
        "data": {"cidrs": cidrs},
    }
    with (directory / f"{key}.json").open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(doc, indent=1) + "\n")  # LF on every OS: no git churn
    return len(cidrs)


def refresh(
    keys: list[str] | None = None, directory: Path = RANGES_DIR, timeout: float = 20.0
) -> dict[str, str]:
    """Download and snapshot each source. Returns key -> 'N prefixes' or the error; one
    failing vendor never blocks the others (and the old snapshot stays in place)."""
    import httpx

    results: dict[str, str] = {}
    headers = {"User-Agent": "citewise-range-refresh/1.0"}
    with httpx.Client(timeout=timeout, follow_redirects=True, headers=headers) as client:
        for key in keys or list(SOURCES):
            try:
                bodies = {}
                for url in SOURCES[key]:
                    r = client.get(url)
                    r.raise_for_status()
                    bodies[url] = r.text
                results[key] = f"{snapshot(key, bodies, directory)} prefixes"
            except Exception as exc:  # network, HTTP, or format: report and continue
                results[key] = f"FAILED: {type(exc).__name__}: {str(exc)[:120]}"
    return results
