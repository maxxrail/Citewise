"""robots.txt evaluation per RFC 9309 (the Robots Exclusion Protocol).

The rules this implements, with their RFC 9309 sections:
- Groups start with one or more `user-agent` lines; a group's rules apply to every agent
  it names (2.1). Agent matching is a case-insensitive match of the crawler's product
  token (2.2.1). A crawler obeys the group(s) naming it; only if none does, the `*`
  group(s) (2.2.1). Several groups naming the same agent are combined (2.2.1).
- `allow` / `disallow` values are path prefixes; `*` matches any run of characters and
  `$` anchors the end (2.2.3). The most specific match wins, i.e. the rule with the most
  octets; if an allow and a disallow are equally specific, allow wins (2.2.2).
- An empty `disallow:` allows everything; no matching rule means allowed (2.2.2).
- `/robots.txt` itself is always allowed (2.2.2).
- Lines are `key: value`, keys case-insensitive, `#` starts a comment, unknown keys are
  ignored (2.2.4) and so is anything before the first `user-agent` line.

Path comparison: both the rule and the request path are percent-decoded for unreserved
characters only, the way the RFC's 2.2.2 examples treat `%7E` and `~` as equal.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from urllib.parse import quote, unquote

_LINE = re.compile(r"^\s*([A-Za-z-]+)\s*:\s*(.*?)\s*$")
MAX_BYTES = 500 * 1024  # RFC 9309 2.5: parse at least 500 KiB; we parse exactly that much
MAX_PATH = 4_096


@dataclass
class Rule:
    allow: bool
    pattern: str  # as written (after unreserved-char decoding)

    @property
    def specificity(self) -> int:
        return len(self.pattern.encode("utf-8"))


@dataclass
class Group:
    agents: list[str] = field(default_factory=list)  # lowercased product tokens
    rules: list[Rule] = field(default_factory=list)


def _norm(path: str) -> str:
    # Non-ASCII is percent-encoded (UTF-8) first, so "/café" and "/caf%C3%A9" compare equal.
    # Then only %-escapes of unreserved chars (RFC 3986 2.3) are decoded; '/', '?' etc. stay
    # encoded so a rule for "/a%2Fb" doesn't start matching "/a/b".
    path = re.sub(r"[^\x00-\x7f]+", lambda m: quote(m.group(0), safe=""), path)
    return re.sub(
        r"%[0-9A-Fa-f]{2}",
        lambda m: (
            c if re.match(r"[A-Za-z0-9\-._~]", c := unquote(m.group(0))) else m.group(0).upper()
        ),
        path,
    )


@lru_cache(maxsize=4096)
def _segments(pattern: str) -> tuple[tuple[str, ...], bool]:
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    return tuple(body.split("*")), anchored


def matches(pattern: str, target: str) -> bool:
    """RFC 9309 path match: a prefix match where '*' is any run of characters and a final
    '$' anchors the end. Linear time: the literal pieces are found left to right with
    str.find (leftmost placement is always safe for '*'-only globs). A regex built from
    '.*' backtracks exponentially on patterns like "/*a*a*a*a*a*b" from an untrusted
    robots.txt, which is how this was found in review."""
    segs, anchored = _segments(pattern)
    first = segs[0]
    if not target.startswith(first):
        return False
    if len(segs) == 1:
        return target == first if anchored else True
    pos = len(first)
    for seg in segs[1:-1]:
        if not seg:
            continue
        i = target.find(seg, pos)
        if i < 0:
            return False
        pos = i + len(seg)
    last = segs[-1]
    if anchored:
        return target.endswith(last) and len(target) - len(last) >= pos
    return not last or target.find(last, pos) >= 0


def parse(text: str) -> list[Group]:
    groups: list[Group] = []
    current: Group | None = None
    last_was_agent = False
    for raw in text[:MAX_BYTES].splitlines():
        line = raw.split("#", 1)[0]
        m = _LINE.match(line)
        if not m:
            continue
        key, value = m.group(1).lower(), m.group(2)
        if key == "user-agent":
            if current is None or not last_was_agent:
                current = Group()
                groups.append(current)
            current.agents.append(value.lower())
            last_was_agent = True
            continue
        last_was_agent = False
        if current is None:
            continue  # rules before any user-agent line belong to no group
        if key in ("allow", "disallow"):
            if key == "disallow" and value == "":
                continue  # "Disallow:" with no path allows everything: no rule
            current.rules.append(Rule(allow=key == "allow", pattern=_norm(value)))
    return groups


def rules_for(groups: list[Group], token: str) -> list[Rule]:
    """The rules a crawler with this product token must obey."""
    t = token.lower()
    named = [g for g in groups if t in g.agents]
    chosen = named or [g for g in groups if "*" in g.agents]
    return [r for g in chosen for r in g.rules]


def is_allowed(groups: list[Group], token: str, path: str) -> tuple[bool, Rule | None]:
    """(allowed?, the deciding rule or None). Path includes the query string if any."""
    if path.split("?", 1)[0] == "/robots.txt":
        return True, None
    target = _norm((path or "/")[:MAX_PATH])
    best: Rule | None = None
    for rule in rules_for(groups, token):
        if not rule.pattern or not matches(rule.pattern, target):
            continue
        if (
            best is None
            or rule.specificity > best.specificity
            or (rule.specificity == best.specificity and rule.allow and not best.allow)
        ):
            best = rule
    return (best is None or best.allow), best


def report(text: str, tokens: list[str], paths: list[str]) -> list[dict[str, object]]:
    """One row per (token, path): allowed?, and the rule that decided it."""
    groups = parse(text)
    has_star = any("*" in g.agents for g in groups)
    rows = []
    for token in tokens:
        named = any(token.lower() in g.agents for g in groups)
        group = token if named else "*" if has_star else "none"
        for p in paths:
            ok, rule = is_allowed(groups, token, p)
            rows.append(
                {
                    "token": token,
                    "path": p,
                    "allowed": ok,
                    "rule": None
                    if rule is None
                    else f"{'Allow' if rule.allow else 'Disallow'}: {rule.pattern}",
                    "group": group,
                }
            )
    return rows
