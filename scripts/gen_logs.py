# ruff: noqa: E501  (user-agent strings and traffic tables are long by nature)
"""Generate a realistic synthetic access log for the crawler-analytics demo (Module 7).

    uv run python scripts/gen_logs.py                         # 500k lines, combined format
    uv run python scripts/gen_logs.py --lines 1000000 --format csv --out data/logs/cdn.csv

Seeded and deterministic. Traffic mix (by request share, defaults):
- ordinary traffic (~72%): people on real browser UAs, plus Googlebot, Bingbot, uptime
  monitors and generic scrapers, which are not AI bots and must not be counted as such;
- AI bots (~23%): every bot in data/bots.yaml, weighted roughly like real sites see them
  (OpenAI, Anthropic, Meta and Amazon crawl most). Bots with published IP ranges come from
  an address inside those ranges (they verify); the others come from cloud-looking IPs;
- spoofed AI bots (~3%): GPTBot / ClaudeBot / PerplexityBot UAs from residential-looking
  IPs outside every published range (scrapers pretending, to get past allowlists);
- AI-referred visits (~2%): people arriving from chatgpt.com, perplexity.ai, gemini, claude.ai
  or with utm_source=chatgpt.com, landing mostly on product and comparison pages.

Bots behave like bots: training crawlers sweep the whole site (including old URLs that
now 404), user-triggered fetchers hit the popular pages, and a few error spikes (5xx) are
served to crawlers during a "deploy".
"""

from __future__ import annotations

import argparse
import csv
import ipaddress
import random
import sys
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from citewise.services.crawl import bots

PAGES = [
    "/", "/pricing", "/about", "/contact", "/faq", "/returns", "/shipping", "/blog",
    "/products/tempo", "/products/long-run", "/products/trail", "/products/wide-fit",
    "/compare/stridelab-vs-hoka", "/compare/stridelab-vs-altra", "/compare/wide-toe-box-shoes",
    "/guides/first-marathon-shoes", "/guides/wide-feet-running", "/guides/heel-drop-explained",
    "/guides/trail-vs-road", "/guides/how-to-size-running-shoes", "/docs/fit-finder",
    "/blog/black-toenails", "/blog/60-day-trial", "/blog/marathon-training-week-1",
    "/blog/foot-shaped-toe-box", "/blog/plantar-fasciitis-shoes", "/careers", "/press",
    "/sustainability", "/stores", "/size-chart", "/warranty", "/trial", "/reviews",
]  # fmt: skip
OLD_PAGES = ["/products/tempo-v1", "/sale-2024", "/blog/old-post", "/shop?page=12", "/wp-login.php"]
# Taskflow (the second demo brand) is project-management software, not shoes.
SITES: dict[str, tuple[list[str], list[str]]] = {
    "stridelab": (PAGES, OLD_PAGES),
    "taskflow": (
        [
            "/",
            "/pricing",
            "/features",
            "/client-portal",
            "/integrations",
            "/about",
            "/contact",
            "/compare/taskflow-vs-asana",
            "/compare/taskflow-vs-monday",
            "/compare/taskflow-vs-trello",
            "/for/agencies",
            "/for/small-teams",
            "/templates",
            "/templates/client-onboarding",
            "/blog",
            "/blog/agency-project-management",
            "/blog/move-off-spreadsheets",
            "/blog/client-approvals",
            "/docs",
            "/docs/import-from-trello",
            "/docs/client-portal-setup",
            "/security",
            "/careers",
            "/changelog",
            "/status",
            "/signup",
            "/login",
        ],
        ["/features-2023", "/docs/v1/api", "/blog/old-launch", "/app?page=3", "/wp-login.php"],
    ),
}
ASSETS = [
    "/static/app.js",
    "/static/app.css",
    "/favicon.ico",
    "/img/hero.webp",
    "/robots.txt",
    "/sitemap.xml",
]

BROWSERS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
]  # fmt: skip
NON_AI_BOTS = [
    "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
    "UptimeRobot/2.0 (http://www.uptimerobot.com/)",
    "python-requests/2.32.3",
    "curl/8.7.1",
]
HUMAN_REFS = [
    "-",
    "-",
    "-",
    "https://www.google.com/",
    "https://duckduckgo.com/",
    "https://t.co/x1y2",
]
AI_REFS = [
    ("https://chatgpt.com/", 0.45), ("https://www.perplexity.ai/", 0.2), ("https://gemini.google.com/", 0.12),
    ("https://claude.ai/", 0.1), ("https://copilot.microsoft.com/", 0.05), ("", 0.08),  # "" -> utm only
]  # fmt: skip
# Relative crawl volume per bot (roughly the shape published AI-traffic studies report).
BOT_WEIGHT = {
    "GPTBot": 12, "OAI-SearchBot": 6, "ChatGPT-User": 9, "OAI-AdsBot": 0.3, "ClaudeBot": 10,
    "Claude-SearchBot": 2, "Claude-User": 3, "Claude-Agent": 0.5, "anthropic-ai": 0.2,
    "Claude-Web": 0.1, "PerplexityBot": 4, "Perplexity-User": 4, "Google-Agent": 0.5,
    "Google-GeminiNotebook": 0.4, "Google-NotebookLM": 0.2, "Google-CloudVertexBot": 0.3,
    "GoogleOther": 2, "Applebot": 4, "CCBot": 3, "meta-externalagent": 9,
    "meta-webindexer": 1, "meta-externalfetcher": 1, "Amazonbot": 6, "Amzn-SearchBot": 0.6,
    "Amzn-User": 0.5, "DuckAssistBot": 1, "MistralAI-User": 0.4, "MistralAI-Index": 0.3,
    "MistralAI-Training": 0.3, "Bytespider": 5,
}  # fmt: skip
SPOOF_AS = ["GPTBot", "ClaudeBot", "PerplexityBot", "GPTBot", "ChatGPT-User"]


class Gen:
    def __init__(self, seed: int, start: datetime, days: int, site: str = "stridelab") -> None:
        self.pages, self.old_pages = SITES.get(site, SITES["stridelab"])
        self.r = random.Random(seed)
        self.start, self.span = start, days * 86_400
        self.cat = bots.catalog()
        self.page_w = [1 / (i + 1) ** 0.9 for i in range(len(self.pages))]  # Zipf-ish popularity
        self.nets: dict[str, list[ipaddress.IPv4Network | ipaddress.IPv6Network]] = {}
        for b in self.cat.bots:
            if b.ranges and b.ranges not in self.nets and bots.ranges(b.ranges) is not None:
                self.nets[b.ranges] = self._networks(b.ranges)
        self.all_ranges = [rs for k in self.nets if (rs := bots.ranges(k)) is not None]
        self.bot_names = [b.name for b in self.cat.bots]
        self.bot_w = [BOT_WEIGHT.get(n, 0.5) for n in self.bot_names]
        self.cloud = [self._rand_ip() for _ in range(400)]  # stable "cloud" IPs per unranged bot
        self.people = [self._rand_ip() for _ in range(20_000)]

    def _networks(self, key: str) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
        import json

        doc = json.loads((bots.RANGES_DIR / f"{key}.json").read_text(encoding="utf-8"))
        cidrs = bots.parse_prefixes(doc.get("data", doc))
        nets = [ipaddress.ip_network(c, strict=False) for c in cidrs]
        v4 = [n for n in nets if n.version == 4]
        return v4 or nets

    def _rand_ip(self) -> str:
        """A public-looking IPv4 address outside every vendor range (for people, spoofers)."""
        while True:
            ip = ".".join(str(x) for x in (self.r.randint(11, 223), self.r.randint(0, 255),
                                            self.r.randint(0, 255), self.r.randint(1, 254)))  # fmt: skip
            a = ipaddress.ip_address(ip)
            if a.is_global and not any(rs.contains(ip) for rs in getattr(self, "all_ranges", [])):
                return ip

    def _ip_in(self, key: str) -> str:
        net = self.r.choice(self.nets[key])
        if net.num_addresses <= 2:
            return str(net.network_address)
        return str(net.network_address + self.r.randint(1, min(net.num_addresses - 2, 1 << 24)))

    def _ts(self, i: int, n: int) -> datetime:
        # Monotonic with jitter, denser in daytime: map i to a time, then wobble.
        base = self.span * i / n
        return self.start + timedelta(seconds=base + self.r.uniform(-30, 30))

    def _page(self) -> str:
        return self.r.choices(self.pages, self.page_w)[0]

    def lines(self, n: int) -> Iterator[tuple[datetime, str, str, str, int, int, str, str]]:
        deploy = (int(n * 0.61), int(n * 0.615))  # a short window serving 503s
        for i in range(n):
            ts = self._ts(i, n)
            roll = self.r.random()
            if roll < 0.23:  # AI bot
                name = self.r.choices(self.bot_names, self.bot_w)[0]
                bot = self.cat.by_name(name)
                ip = (
                    self._ip_in(bot.ranges)
                    if bot.ranges in self.nets
                    else self.cloud[self.bot_names.index(name) % 400]
                )
                if bot.category in ("training", "search"):
                    path = (
                        self.r.choice(self.pages + self.old_pages + ASSETS[-2:])
                        if self.r.random() < 0.9
                        else self._page()
                    )
                else:
                    path = self._page()
                ua, ref = bot.example, "-"
            elif roll < 0.26:  # spoofed AI bot
                bot = self.cat.by_name(self.r.choice(SPOOF_AS))
                ip, ua, ref = self.r.choice(self.people[:500]), bot.example, "-"
                path = self.r.choice(self.pages + self.old_pages)
            elif roll < 0.28:  # AI-referred human visit
                ref_host = self.r.choices([h for h, _ in AI_REFS], [w for _, w in AI_REFS])[0]
                landing = self.r.choices(self.pages[:20], self.page_w[:20])[0]
                path = landing + (
                    "?utm_source=chatgpt.com" if not ref_host or self.r.random() < 0.3 else ""
                )
                ip, ua, ref = self.r.choice(self.people), self.r.choice(BROWSERS), ref_host or "-"
            else:  # ordinary traffic
                if self.r.random() < 0.12:
                    ua, ip = self.r.choice(NON_AI_BOTS), self.r.choice(self.cloud)
                else:
                    ua, ip = self.r.choice(BROWSERS), self.r.choice(self.people)
                path = self._page() if self.r.random() < 0.7 else self.r.choice(ASSETS)
                ref = self.r.choice(HUMAN_REFS)
            status = 200
            if path in self.old_pages:
                status = 404 if path != "/wp-login.php" else 403
            elif deploy[0] <= i < deploy[1] and self.r.random() < 0.7:
                status = 503
            elif self.r.random() < 0.004:
                status = 500
            elif self.r.random() < 0.05 and ua in BROWSERS:
                status = 304
            size = 0 if status in (304,) else self.r.randint(800, 90_000)
            method = "HEAD" if self.r.random() < 0.01 else "GET"
            yield ts, ip, method, path, status, size, ref, ua


def write_combined(rows: Iterator[tuple], out: Path) -> None:  # type: ignore[type-arg]
    with out.open("w", encoding="utf-8", newline="\n") as f:
        for ts, ip, method, path, status, size, ref, ua in rows:
            stamp = ts.strftime("%d/%b/%Y:%H:%M:%S +0000")
            f.write(
                f'{ip} - - [{stamp}] "{method} {path} HTTP/1.1" {status} {size} "{ref}" "{ua}"\n'
            )


def write_csv(rows: Iterator[tuple], out: Path) -> None:  # type: ignore[type-arg]
    with out.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["EdgeStartTimestamp", "ClientIP", "ClientRequestMethod", "ClientRequestURI",
                    "EdgeResponseStatus", "EdgeResponseBytes", "ClientRequestReferer",
                    "ClientRequestUserAgent"])  # fmt: skip
        for ts, ip, method, path, status, size, ref, ua in rows:
            w.writerow([int(ts.timestamp() * 1e9), ip, method, path, status, size,
                        "" if ref == "-" else ref, ua])  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--lines", type=int, default=500_000)
    ap.add_argument("--format", choices=("combined", "csv"), default="combined")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--start", default="2026-11-16", help="First day (UTC), YYYY-MM-DD.")
    ap.add_argument("--site", choices=sorted(SITES), default="stridelab", help="Page set to use.")
    a = ap.parse_args()
    out = a.out or Path("data/logs") / (
        "sample_access.log" if a.format == "combined" else "sample_cdn.csv"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    start = datetime.fromisoformat(a.start).replace(tzinfo=UTC)
    gen = Gen(a.seed, start, a.days, site=a.site)
    (write_combined if a.format == "combined" else write_csv)(gen.lines(a.lines), out)
    print(f"wrote {a.lines:,} lines to {out} ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
