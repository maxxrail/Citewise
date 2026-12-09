"""Re-score stored pages with the current judge (prompt, rubric, model) and checks.

Human labels belong to exact pages (`page_sha`), so a judge change is measured by judging
the *same* pages again, not by generating new ones. This reads a label queue, rebuilds
what the judge sees for each page, and writes a new queue with fresh `judge` and `final`
scores; `citewise eval calibrate --queue <new> --scores-from queue` then compares them with
the human labels.

The live eval keeps each page's Markdown but not its brief, so the brief is rebuilt from
the golden case (questions, format, rival, must-mention facts) and the passages are the
KB chunks the page cites. The original brief also had an LLM-written audience, angle and
word count. Compare a changed judge with a baseline re-judged the same way, not with the
queue's original scores.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from citewise.core.config import Settings
from citewise.evals.harness import Sandbox

log = logging.getLogger(__name__)


def kb_chunks(kb_dir: Path, settings: Settings) -> dict[str, str]:
    """Chunk key -> text, chunked exactly as `kb ingest` does (no DB, no embeddings)."""
    from citewise.services.kb.ingest import chunk_text, collect_docs

    out: dict[str, str] = {}
    for doc in collect_docs(str(kb_dir), None, live=False):
        for c in chunk_text(
            doc.text,
            doc.title,
            chunk_tokens=settings.kb_chunk_tokens,
            overlap_tokens=settings.kb_chunk_overlap,
        ):
            out[f"{doc.slug}#{c.ord}"] = c.text
    return out


def rebuild_brief(case: dict[str, Any], chunks: dict[str, str], markdown: str) -> dict[str, Any]:
    """The brief and passages the judge sees for one stored page."""
    from citewise.services.content.checks import marker_keys

    if case.get("kind") == "fact_fix":
        questions = [f"Is it true that {case.get('claim', '').rstrip('.')}?"]
    else:
        questions = list(case.get("target_prompts") or [case["title"]])[:6]
    keys = list(dict.fromkeys([*case.get("evidence_chunk_keys", []), *marker_keys(markdown)]))
    passages = [{"id": k, "text": chunks[k]} for k in keys if k in chunks]
    brief = {
        "questions": questions,
        "targets": questions,
        "format": case.get("format", "faq"),
        "rival": case.get("rival", ""),
        "must_cover_facts": case.get("must_mention", []),
        "required_facts": [case["evidence_quote"]]
        if case.get("kind") == "fact_fix" and case.get("evidence_quote")
        else [],
    }
    return {"brief": brief, "passages": passages, "missing": [k for k in keys if k not in chunks]}


def rejudge(
    box: Sandbox, queue: list[dict[str, Any]], cases: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """New queue rows: same page, fresh judge and final (judge capped by the checks)."""
    from citewise.models.brand import Brand
    from citewise.schemas.content import CritiqueOut
    from citewise.services.content import checks as chk
    from citewise.services.content.outputs import parse_markdown
    from citewise.services.content.pipeline import Deps, _call, _judge_rubric, judged, score
    from citewise.services.content.voice import load_voice
    from citewise.services.panel.common import resolve_brand

    by_id = {c["id"]: c for c in cases}
    deps = Deps(box.chat, box.embedder, box.settings)
    box.ensure_brands()
    kb_cache: dict[str, dict[str, str]] = {}
    out = []
    for row in queue:
        case = by_id.get(row["case_id"])
        if case is None:
            log.warning("rejudge: no golden case %s, skipped", row["case_id"])
            continue
        name = case["brand"]
        if name not in kb_cache:
            kb_cache[name] = kb_chunks(
                box.settings.brands_dir.parent / "kb" / name.lower(), box.settings
            )
        built = rebuild_brief(case, kb_cache[name], row["markdown"])
        with box.factory() as s:
            brand: Brand = resolve_brand(s, name)
            competitors, aliases = list(brand.competitors), list(brand.aliases)
        voice = load_voice(name, box.settings.brands_dir)
        draft = parse_markdown(row["markdown"])
        passages = {p["id"]: p["text"] for p in built["passages"]}
        checks = chk.run_checks(
            draft,
            passages=passages,
            brief=built["brief"],
            voice=voice,
            competitors=competitors,
            brand_names=[name, *aliases],
        )
        critique: CritiqueOut = _call(
            deps,
            "critique",
            CritiqueOut,
            box.settings.model_judge,
            rubric=_judge_rubric(),
            brand=name,
            voice=voice["text"],
            brief=built["brief"],
            comments=[],
            passages=built["passages"],
            draft=row["markdown"],
        )
        scores = score(judged(critique), checks)
        crit = scores["criteria"]
        out.append(
            {
                **row,
                "judge": {c: v["judge"] for c, v in crit.items()},
                "final": {c: v["score"] for c, v in crit.items()},
                "caps": checks.caps,
                "rejudged": {
                    "model": box.settings.model_judge,
                    "missing_passages": built["missing"],
                    "issues": {c: v["issues"] for c, v in crit.items()},
                },
            }
        )
    return out
