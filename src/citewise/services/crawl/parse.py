"""Streaming log parsers: one `Hit` per request, generated line by line.

Nothing here holds more than one line in memory, so a 1M-line file costs the same RAM as
a 10-line one. Lines that don't parse are counted by the caller, never raised: real logs
contain truncated lines, binary junk from scanners and header rows.

Formats:
- `combined`: Nginx/Apache "combined" (common log format + referer + user agent),
  `1.2.3.4 - - [10/Oct/2026:13:55:36 +0000] "GET /path HTTP/1.1" 200 2326 "ref" "ua"`.
- `csv`: CDN exports (Cloudflare Logpush / Vercel-like). Column names are matched
  case-insensitively from a small alias list, so either vendor's export works unchanged.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, TextIO

Format = Literal["combined", "csv"]


@dataclass(frozen=True, slots=True)
class Hit:
    ts: datetime
    ip: str
    method: str
    path: str  # request target as logged (may include a query string)
    status: int
    bytes: int
    referrer: str
    user_agent: str


_COMBINED = re.compile(
    r'^(?P<ip>\S+) \S+ \S+ \[(?P<ts>[^\]]+)\] "(?P<method>[A-Z]+) (?P<path>\S+)(?: [^"]*)?" '
    r'(?P<status>\d{3}) (?P<bytes>\d+|-)(?: "(?P<ref>[^"]*)" "(?P<ua>[^"]*)")?'
)
_MONTHS = {m: i for i, m in enumerate(
    ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1
)}  # fmt: skip


def _clf_time(s: str) -> datetime:
    """'10/Oct/2026:13:55:36 +0000' -> aware UTC datetime. Hand-rolled: strptime is the
    single slowest step on a 500k-line file (about 5x slower than slicing)."""
    day, mon, year = int(s[0:2]), _MONTHS[s[3:6]], int(s[7:11])
    hh, mm, ss = int(s[12:14]), int(s[15:17]), int(s[18:20])
    dt = datetime(year, mon, day, hh, mm, ss, tzinfo=UTC)
    tz = s[21:26]
    if tz and tz not in ("+0000", "-0000"):
        sign = 1 if tz[0] == "+" else -1
        offset = sign * (int(tz[1:3]) * 3600 + int(tz[3:5]) * 60)
        dt = datetime.fromtimestamp(dt.timestamp() - offset, UTC)
    return dt


def parse_combined_line(line: str) -> Hit | None:
    m = _COMBINED.match(line)
    if m is None:
        return None
    try:
        ts = _clf_time(m["ts"])
    except (ValueError, KeyError, IndexError):
        return None
    b = m["bytes"]
    return Hit(
        ts=ts,
        ip=m["ip"],
        method=m["method"],
        path=m["path"],
        status=int(m["status"]),
        bytes=0 if b == "-" else int(b),
        referrer="" if m["ref"] in (None, "-") else m["ref"],
        user_agent=m["ua"] or "",
    )


# CSV column aliases (lowercased): Cloudflare Logpush field names first, then Vercel-ish.
_CSV_ALIASES: dict[str, tuple[str, ...]] = {
    "ts": ("edgestarttimestamp", "timestamp", "time", "date", "datetime"),
    "ip": ("clientip", "ip", "client_ip", "remote_addr", "x-forwarded-for"),
    "method": ("clientrequestmethod", "method", "request_method"),
    "path": ("clientrequesturi", "clientrequestpath", "path", "uri", "url", "request_path"),
    "status": ("edgeresponsestatus", "status", "status_code", "response_status"),
    "bytes": ("edgeresponsebytes", "bytes", "response_bytes", "size"),
    "referrer": ("clientrequestreferer", "referer", "referrer"),
    "user_agent": ("clientrequestuseragent", "user_agent", "useragent", "user-agent", "ua"),
}
_REQUIRED = ("ts", "ip", "path", "user_agent")


def _csv_time(v: str) -> datetime:
    v = v.strip()
    if v.isdigit():  # Cloudflare: Unix seconds, ms or ns
        n = int(v)
        secs = n / 1e9 if n > 1e15 else n / 1e3 if n > 1e11 else n
        return datetime.fromtimestamp(secs, UTC)
    dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _csv_columns(header: list[str]) -> dict[str, int]:
    low = [h.strip().lower() for h in header]
    cols = {}
    for field, aliases in _CSV_ALIASES.items():
        for a in aliases:
            if a in low:
                cols[field] = low.index(a)
                break
    missing = [f for f in _REQUIRED if f not in cols]
    if missing:
        raise ValueError(f"CSV header is missing column(s) for {missing}: got {header}")
    return cols


def parse_csv(lines: Iterable[str]) -> Iterator[Hit | None]:
    reader = csv.reader(lines)
    try:
        cols = _csv_columns(next(reader))
    except StopIteration:
        return

    def get(row: list[str], field: str, default: str = "") -> str:
        i = cols.get(field)
        return row[i] if i is not None and i < len(row) else default

    for row in reader:
        try:
            path = get(row, "path")
            if "://" in path:  # a full URL: keep path + query
                path = "/" + path.split("://", 1)[1].partition("/")[2]
            ip = get(row, "ip").split(",")[0].strip()  # X-Forwarded-For: client first
            yield Hit(
                ts=_csv_time(get(row, "ts")),
                ip=ip,
                method=(get(row, "method") or "GET").upper(),
                path=path or "/",
                status=int(get(row, "status") or 0),
                bytes=int(get(row, "bytes") or 0),
                referrer=get(row, "referrer"),
                user_agent=get(row, "user_agent"),
            )
        except (ValueError, IndexError):
            yield None


def detect_format(path: Path) -> Format:
    with path.open(encoding="utf-8", errors="replace") as f:
        first = f.readline()
    return "combined" if _COMBINED.match(first) else "csv"


def iter_hits(stream: TextIO, fmt: Format) -> Iterator[Hit | None]:
    """Yield a Hit per line, or None for a line that didn't parse (the caller counts it)."""
    if fmt == "csv":
        yield from parse_csv(stream)
        return
    for line in stream:
        yield parse_combined_line(line)


def open_log(path: Path) -> TextIO:
    """Text stream over a log, transparently gunzipping `.gz` (rotated logs usually are)."""
    if path.suffix == ".gz":
        import gzip

        return io.TextIOWrapper(gzip.open(path, "rb"), encoding="utf-8", errors="replace")
    return path.open(encoding="utf-8", errors="replace", newline="")
