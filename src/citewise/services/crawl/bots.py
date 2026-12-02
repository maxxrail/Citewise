"""AI bot classification, IP verification and AI-referral detection.

All three are driven by data, not code: `data/bots.yaml` (user-agent tokens, vendor,
category, robots token, which IP-range snapshot verifies the bot, AI referrer hosts) and
`ops/bot_ip_ranges/*.json` (the vendors' published IP ranges, snapshotted with a date).

Verification labels:
- verified: the vendor publishes IP ranges and the source IP is inside them.
- spoofed: the vendor publishes IP ranges and the source IP is NOT inside them. Anyone
  can send "GPTBot" in a User-Agent header; scrapers do, to get past bot allowlists.
- unverified: the vendor publishes no ranges, so the claim can't be checked offline
  (reverse-DNS verification would need network calls per IP; see DECISIONS).

Logs repeat the same user agents and IPs constantly, so both lookups are cached: a
500k-line file has a few thousand distinct UAs and tens of thousands of distinct IPs.
"""

from __future__ import annotations

import bisect
import ipaddress
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import parse_qs, urlsplit

import yaml

from citewise.core.config import REPO_ROOT

BOTS_FILE = REPO_ROOT / "data" / "bots.yaml"
RANGES_DIR = REPO_ROOT / "ops" / "bot_ip_ranges"

Category = Literal["training", "search", "user", "other"]
Verification = Literal["verified", "unverified", "spoofed"]


@dataclass(frozen=True)
class Bot:
    name: str  # the user-agent token, e.g. "GPTBot"
    vendor: str
    category: Category
    robots_token: str
    ranges: str | None  # snapshot key in ops/bot_ip_ranges/, or None if none published
    pattern: str  # case-insensitive substring/regex matched against the User-Agent
    example: str = ""  # a documented (or representative) full User-Agent
    robots: str = "unstated"  # honored | may_ignore | unstated (vendor's own words)


@dataclass(frozen=True)
class Catalog:
    bots: tuple[Bot, ...]
    referrers: dict[str, str]  # host -> AI product
    utm_sources: dict[str, str]  # utm_source value -> AI product
    checked: str
    regex: re.Pattern[str]
    robots_only: tuple[str, ...] = ()  # robots.txt tokens with no user agent (Google-Extended)

    def by_name(self, name: str) -> Bot:
        return next(b for b in self.bots if b.name == name)


def load_catalog(path: Path = BOTS_FILE) -> Catalog:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    bots = tuple(
        Bot(
            name=b["name"],
            vendor=b["vendor"],
            category=b["category"],
            robots_token=b.get("robots_token", b["name"]),
            ranges=b.get("ip_ranges"),
            pattern=b.get("match", re.escape(b["name"])),
            example=b.get("example", ""),
            robots=b.get("robots", "unstated"),
        )
        for b in data["bots"]
    )
    # One alternation; named groups map the match back to the bot. Each token must stand
    # alone (no letter, digit or '-' glued to either side), so "ChatGPTBot" is not GPTBot
    # and "my-anthropic-ai-scraper" is not anthropic-ai. The leftmost match wins; at the
    # same position the longer pattern is tried first.
    ordered = sorted(enumerate(bots), key=lambda ib: -len(ib[1].pattern))
    regex = re.compile(
        "|".join(f"(?P<b{i}>(?<![\\w-])(?:{b.pattern})(?![\\w]))" for i, b in ordered),
        re.IGNORECASE,
    )
    referrers = {r["host"].lower(): r["product"] for r in data.get("referrers", [])}
    utm = {u["value"].lower(): u["product"] for u in data.get("utm_sources", [])}
    robots_only = tuple(r["token"] for r in data.get("robots_only", []))
    return Catalog(bots, referrers, utm, str(data.get("checked", "")), regex, robots_only)


@lru_cache(maxsize=1)
def catalog() -> Catalog:
    return load_catalog()


MAX_KEY = 2_048  # cached lookups key on at most this many characters (bounded cache bytes)


def classify_ua(user_agent: str) -> Bot | None:
    return _classify(user_agent[:MAX_KEY])


@lru_cache(maxsize=16_384)
def _classify(user_agent: str) -> Bot | None:
    m = catalog().regex.search(user_agent)
    if m is None or m.lastgroup is None:
        return None
    return catalog().bots[int(m.lastgroup[1:])]


# ---------------------------------------------------------------- IP ranges


@dataclass
class RangeSet:
    """Sorted, merged [start, end] integer intervals per IP version: one bisect per lookup."""

    v4: tuple[list[int], list[int]]
    v6: tuple[list[int], list[int]]
    source: str
    fetched: str

    def contains(self, ip: str) -> bool:
        addr = parse_ip(ip)
        if addr is None:
            return False
        starts, ends = self.v4 if addr.version == 4 else self.v6
        n = int(addr)
        i = bisect.bisect_right(starts, n) - 1
        return i >= 0 and n <= ends[i]


def _merge(
    nets: list[ipaddress.IPv4Network] | list[ipaddress.IPv6Network],
) -> tuple[list[int], list[int]]:
    spans = sorted((int(n.network_address), int(n.broadcast_address)) for n in nets)
    starts: list[int] = []
    ends: list[int] = []
    for s, e in spans:
        if starts and s <= ends[-1] + 1:
            ends[-1] = max(ends[-1], e)
        else:
            starts.append(s)
            ends.append(e)
    return starts, ends


def parse_prefixes(doc: dict[str, Any]) -> list[str]:
    """CIDRs from the vendors' published formats: Google/OpenAI/Perplexity/Apple use
    {"prefixes": [{"ipv4Prefix": ...} | {"ipv6Prefix": ...}]}; a plain {"cidrs": [...]}
    or list is accepted too (our own snapshot format)."""
    if isinstance(doc, list):
        return [str(x) for x in doc]
    if "cidrs" in doc:
        return [str(x) for x in doc["cidrs"]]
    out = []
    for p in doc.get("prefixes", []):
        cidr = p.get("ipv4Prefix") or p.get("ipv6Prefix") or p.get("ip_prefix") or p.get("cidr")
        if cidr:
            out.append(str(cidr))
    return out


def load_ranges(key: str, directory: Path = RANGES_DIR) -> RangeSet:
    path = directory / f"{key}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    cidrs = parse_prefixes(doc.get("data", doc) if isinstance(doc, dict) else doc)
    v4: list[Any] = []
    v6: list[Any] = []
    for c in cidrs:
        net = ipaddress.ip_network(c, strict=False)
        (v4 if net.version == 4 else v6).append(net)
    meta = doc.get("_citewise", {}) if isinstance(doc, dict) else {}
    return RangeSet(_merge(v4), _merge(v6), meta.get("source", ""), meta.get("fetched", ""))  # type: ignore[arg-type]


@lru_cache(maxsize=64)
def ranges(key: str) -> RangeSet | None:
    try:
        return load_ranges(key)
    except FileNotFoundError:
        return None


def parse_ip(raw: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """The client address as servers actually log it: bare, IPv4-mapped IPv6
    (::ffff:1.2.3.4, from dual-stack Node/Java servers), with a port (1.2.3.4:443,
    [2001:db8::1]:443) or with an IPv6 zone. None if it isn't an address at all."""
    s = raw.strip()
    if s.startswith("["):  # [v6]:port
        s = s[1:].split("]", 1)[0]
    elif s.count(":") == 1:  # v4:port
        s = s.split(":", 1)[0]
    s = s.split("%", 1)[0]
    try:
        addr = ipaddress.ip_address(s)
    except ValueError:
        return None
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        return addr.ipv4_mapped
    return addr


@lru_cache(maxsize=65_536)
def verify(bot_name: str, ip: str) -> Verification:
    """An address we can't parse is "unverified", never "spoofed": spoofed is a claim that
    the IP is outside the vendor's ranges, and we can't say that about garbage."""
    bot = catalog().by_name(bot_name)
    rs = ranges(bot.ranges) if bot.ranges else None
    if rs is None or parse_ip(ip) is None:
        return "unverified"
    return "verified" if rs.contains(ip) else "spoofed"


def reset_caches() -> None:
    for f in (catalog, _classify, ranges, verify, _referral):
        f.cache_clear()


# ---------------------------------------------------------------- AI referrals


def ai_referral(referrer: str, path: str) -> tuple[str, str] | None:
    """(AI product, how it was detected) for a human visit that came from an AI product:
    the Referer host, or a utm_source on the landing URL (ChatGPT adds utm_source when it
    links out, and some AI apps send no Referer at all). The cache is keyed on the host
    and utm value only, so millions of distinct URLs can't grow it."""
    host = ""
    if referrer:
        r = referrer[:MAX_KEY]
        host = (urlsplit(r if "://" in r else "https://" + r).hostname or "").lower()
        host = host.removeprefix("www.")[:255]
    utm = ""
    if "utm_source=" in path:
        values = parse_qs(urlsplit(path[:MAX_KEY]).query).get("utm_source", [])
        utm = values[0].lower()[:64] if values else ""
    if not host and not utm:
        return None
    return _referral(host, utm)


@lru_cache(maxsize=4_096)
def _referral(host: str, utm: str) -> tuple[str, str] | None:
    cat = catalog()
    if host:
        for candidate in (host, ".".join(host.split(".")[-2:])):
            if candidate in cat.referrers:
                return cat.referrers[candidate], "referrer"
    if utm and utm in cat.utm_sources:
        return cat.utm_sources[utm], "utm_source"
    return None
