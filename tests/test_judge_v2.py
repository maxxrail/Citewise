"""Checks and tooling added after human-labelling the live content pages (2026-12-08):
table header rows, process wording, point of view, FAQ that restates the body,
one-sided comparisons, Markdown round-trip, and re-judging a label queue."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from citewise.cli import app
from citewise.core.config import Settings
from citewise.evals import calibration
from citewise.evals.harness import Sandbox
from citewise.evals.rejudge import kb_chunks, rebuild_brief, rejudge
from citewise.services.content import checks as chk
from citewise.services.content.outputs import parse_markdown, render_markdown
from citewise.services.content.voice import parse_voice

runner = CliRunner()
PASSAGES = {
    "pricing#0": "Linear Free costs $0 for everyone. Basic costs $10 per user per month.",
    "competitors#0": "Teams compare Linear with Jira, which costs $8 per user per month.",
}


def _run(
    sections: list[dict[str, str]],
    faq: list[dict[str, str]] | None = None,
    voice: dict[str, Any] | None = None,
    **brief: Any,
) -> chk.Checks:
    draft = {
        "title": "Linear pricing",
        "summary": "Linear Free costs $0 [kb:pricing#0].",
        "sections": sections,
        "faq": faq or [],
    }
    return chk.run_checks(
        draft,
        passages=PASSAGES,
        brief={"word_count": 800, "questions": ["How much does Linear cost?"], **brief},
        voice=voice or {},
        competitors=["Jira"],
        brand_names=["Linear"],
    )


TABLE = (
    "| Plan | Linear | Jira |\n|---|---|---|\n"
    "| Paid | $10 per user per month [kb:pricing#0] | $8 per user per month [kb:competitors#0] |"
)


# ---------------------------------------------------------------- table header rows


def test_a_table_header_naming_a_company_is_not_an_unsupported_claim() -> None:
    c = _run([{"heading": "How do prices compare?", "body": TABLE}], format="comparison")
    assert c.unsupported == [] and c.guardrails_ok
    assert c.aeo["comparison_table"] and c.empty_cells == 0
    # so redaction keeps the header
    assert redact_keeps_header(c)


def redact_keeps_header(c: chk.Checks) -> bool:
    draft = {"title": "t", "summary": "s", "sections": [{"heading": "h", "body": TABLE}], "faq": []}
    return "| Plan | Linear | Jira |" in chk.redact(draft, c)["sections"][0]["body"]


def test_a_number_in_a_header_row_is_still_checked() -> None:
    body = "| Plan | Price in 2031 |\n|---|---|\n| Free | $0 [kb:pricing#0] |"
    c = _run([{"heading": "Prices", "body": body}])
    assert [u["reason"] for u in c.unsupported] == ["heading_number_not_in_kb"]


def test_a_comparison_table_needs_a_header_row() -> None:
    headerless = "|---|---|---|\n| Paid | $10 [kb:pricing#0] | $8 [kb:competitors#0] |"
    c = _run([{"heading": "How do prices compare?", "body": headerless}], format="comparison")
    assert c.aeo["comparison_table"] is False


# ---------------------------------------------------------------- one-sided comparison


def test_a_one_sided_comparison_caps_coverage() -> None:
    body = (
        "| Plan | Linear | Jira |\n|---|---|---|\n"
        "| Free | $0 [kb:pricing#0] | Not covered |\n"
        "| Basic | $10 per user per month [kb:pricing#0] | - |"
    )
    c = _run([{"heading": "How do prices compare?", "body": body}], format="comparison")
    assert c.empty_cells == 2 and c.caps["coverage"] <= 3
    assert any("One-sided comparison" in i for i in c.issues["coverage"])


def test_empty_cells_only_count_on_comparison_pages() -> None:
    body = "| Plan | Note |\n|---|---|\n| Free | - |\n| Basic | - |"
    assert _run([{"heading": "Plans", "body": body}], format="faq").empty_cells == 0


# ---------------------------------------------------------------- tone


@pytest.mark.parametrize(
    "sentence",
    [
        "Jira pricing is not covered here.",
        "Monthly prices are not detailed in our sources.",
        "This page does not say what Jira costs.",
        "The passages do not list Jira's limits.",
        "To be direct: Linear is cheaper.",
    ],
)
def test_process_wording_caps_tone(sentence: str) -> None:
    c = _run([{"heading": "Prices", "body": sentence}])
    assert c.process_leaks and c.caps["tone"] <= 3


def test_ordinary_sentences_are_not_process_leaks() -> None:
    body = "Returns are covered for 60 days. Our team answers in a day. Sources of truth vary."
    c = _run([{"heading": "Returns", "body": body}])
    assert c.process_leaks == []


def test_point_of_view_from_the_voice_file() -> None:
    voice = parse_voice('## Point of view\n"We" for Taskflow, "you" for the reader.\n')
    assert voice["first_person"] is True
    assert parse_voice('## Point of view\nThird person ("Linear").\n')["first_person"] is False
    third = _run([{"heading": "Prices", "body": "Linear ships in the US."}], voice=voice)
    assert not third.point_of_view_ok and third.caps["tone"] == 4  # "US" is not "us"
    first = _run([{"heading": "Prices", "body": "We ship in the US."}], voice=voice)
    assert first.point_of_view_ok and first.caps["tone"] == 5


# ---------------------------------------------------------------- originality


def _faq(*questions: str) -> list[dict[str, str]]:
    return [{"question": q, "answer": "Free costs $0 [kb:pricing#0]."} for q in questions]


HEADINGS = [
    {"heading": h, "body": "Free costs $0 [kb:pricing#0]."}
    for h in ("How much does Linear cost?", "Is Linear free?", "What does Basic include?")
]


def test_an_faq_that_restates_the_body_caps_originality() -> None:
    faq = _faq("How much does Linear cost?", "Is Linear free?", "What does Basic include?")
    c = _run(HEADINGS, faq)
    assert len(c.faq_mirrors) == 3 and c.caps["originality"] == 3


def test_one_faq_entry_per_heading_is_fine_below_the_threshold() -> None:
    faq = _faq("How much does Linear cost?", "Can I import from Jira?", "Is there a trial?")
    c = _run(HEADINGS, faq)
    assert len(c.faq_mirrors) == 1 and c.caps["originality"] == 5


# ---------------------------------------------------------------- Markdown round-trip


def test_parse_markdown_inverts_render_markdown() -> None:
    draft = {
        "title": "Linear vs Jira",
        "summary": "Linear Free costs $0 [kb:pricing#0].\nSecond line.",
        "sections": [
            {"heading": "How do prices compare?", "body": TABLE},
            {"heading": "Details", "body": "Text.\n\n### A sub-heading\n\nMore text."},
        ],
        "faq": [{"question": "Is Linear free?", "answer": "Yes [kb:pricing#0]."}],
    }
    md = render_markdown(draft)
    assert parse_markdown(md) == draft
    assert render_markdown(parse_markdown(md)) == md


# ---------------------------------------------------------------- re-judging


def test_kb_chunks_match_ingest_keys(settings: Settings) -> None:
    chunks = kb_chunks(settings.brands_dir.parent / "kb" / "linear", settings)
    assert "pricing#0" in chunks and "Free" in chunks["pricing#0"]


def test_rebuild_brief_uses_the_case_and_the_cited_chunks() -> None:
    case = {
        "id": "x",
        "brand": "Linear",
        "kind": "fact_fix",
        "claim": "Linear cut its free plan.",
        "evidence_chunk_keys": ["pricing#0"],
        "evidence_quote": "Free costs $0.",
        "must_mention": ["$0"],
        "format": "faq",
    }
    md = "# T\n\nNo [kb:pricing#0]. Also [kb:competitors#0] and [kb:gone#9]."
    built = rebuild_brief(case, PASSAGES, md)
    assert built["brief"]["questions"] == ["Is it true that Linear cut its free plan?"]
    assert built["brief"]["required_facts"] == ["Free costs $0."]
    assert [p["id"] for p in built["passages"]] == ["pricing#0", "competitors#0"]
    assert built["missing"] == ["gone#9"]


def _live_queue() -> list[dict[str, Any]]:
    path = calibration.LABEL_QUEUE.with_name("label_queue.live.jsonl")
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()[:2]]


def test_rejudge_scores_the_same_pages_again(settings: Settings) -> None:
    from citewise.evals.content_suite import CASES
    from citewise.evals.harness import load_jsonl

    queue = _live_queue()
    box = Sandbox(settings)
    try:
        rows = rejudge(box, queue, load_jsonl(CASES))
    finally:
        box.close()
    assert [r["page_sha"] for r in rows] == [q["page_sha"] for q in queue]
    for r in rows:
        assert set(r["judge"]) == set(r["final"]) == set(r["caps"])
        assert all(r["final"][c] == min(r["judge"][c], r["caps"][c]) for c in r["caps"])
        assert r["rejudged"]["missing_passages"] == []
    assert rows[1]["caps"]["coverage"] == 3  # content-002: the Jira column is "Not covered"


def test_calibrate_can_take_scores_from_a_rejudged_queue() -> None:
    crit = ("factuality", "coverage", "tone", "aeo_structure", "originality")
    rows, labels = [], []
    for k in range(6):
        s = 1 + k % 5
        md = f"# page {k}"
        rows.append({"case_id": f"c{k}", "page_sha": calibration.page_hash(md),
                     "judge": dict.fromkeys(crit, s), "final": dict.fromkeys(crit, s)})  # fmt: skip
        # the label was made next to different (old) scores
        labels.append({"case_id": f"c{k}", "page_sha": rows[-1]["page_sha"],
                       "scores": dict.fromkeys(crit, s), "judge": dict.fromkeys(crit, 1),
                       "final": dict.fromkeys(crit, 1)})  # fmt: skip
    old = calibration.calibrate(rows, labels, "human")
    new = calibration.calibrate(rows, labels, "human", scores_from_queue=True)
    assert old.rows[-1].kappa_final != pytest.approx(1.0)
    assert new.rows[-1].kappa_final == pytest.approx(1.0)


def test_rejudge_and_calibrate_cli(tmp_path: Path) -> None:
    queue = tmp_path / "queue.jsonl"
    queue.write_text("".join(json.dumps(r) + "\n" for r in _live_queue()), encoding="utf-8")
    out = tmp_path / "rejudged.jsonl"
    r = runner.invoke(
        app, ["eval", "rejudge", "--mode", "mock", "--queue", str(queue), "--out", str(out)]
    )
    assert r.exit_code == 0, r.output
    assert len(out.read_text(encoding="utf-8").splitlines()) == 2
    labels = tmp_path / "labels.jsonl"
    labels.write_text("", encoding="utf-8")
    report = tmp_path / "cal.md"
    r = runner.invoke(
        app,
        ["eval", "calibrate", "--queue", str(out), "--labels", str(labels),
         "--scores-from", "queue", "--out", str(report)],
    )  # fmt: skip
    assert r.exit_code == 0, r.output
    assert "claude-" in report.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("query", "rival", "own"),
    [
        ("linear vs jira pricing", "Jira", "linear pricing"),
        ("is linear cheaper than jira", "Jira", "is linear cheaper"),
        (
            "is stridelab or hoka better for a wide toe box",
            "Hoka",
            "is stridelab better for a wide toe box",
        ),
        (
            "can i import asana projects into taskflow",
            "Asana",
            "can i import projects into taskflow",
        ),
        ("asanas are yoga", "Asana", "asanas are yoga"),  # whole words only
    ],
)
def test_comparison_briefs_also_search_the_brands_own_side(
    query: str, rival: str, own: str
) -> None:
    from citewise.services.content.pipeline import without_rival

    assert without_rival(query, rival) == own


def test_redaction_removes_a_table_it_emptied() -> None:
    body = "Prices per user:\n\n| Plan | Price |\n|---|---|\n| Pro | $99 per user [kb:pricing#0] |"
    draft = {"title": "t", "summary": "s", "sections": [{"heading": "h", "body": body}], "faq": []}
    c = _run([{"heading": "h", "body": body}])
    assert c.unsupported  # $99 is not in the passage
    out = chk.redact(draft, c)["sections"][0]["body"]
    assert "|" not in out and out.startswith("Prices per user:")


def test_the_judges_originality_counts_only_for_generic_filler() -> None:
    from citewise.services.content.pipeline import score

    clean = _run(HEADINGS, _faq("Can I import from Jira?", "Is there a trial?", "Who is it for?"))
    assert clean.caps["originality"] == 5

    def judge(orig: int) -> dict[str, dict[str, Any]]:
        out = {c: {"judge": 5, "judge_issues": [], "rationale": ""} for c in chk.CRITERIA}
        out["originality"] = {"judge": orig, "judge_issues": ["repeated"], "rationale": ""}
        return out

    assert score(judge(3), clean)["criteria"]["originality"]["score"] == 5  # advisory
    assert score(judge(2), clean)["criteria"]["originality"]["score"] == 2  # filler counts
    mirrored = _run(
        HEADINGS, _faq("How much does Linear cost?", "Is Linear free?", "What does Basic include?")
    )
    assert score(judge(5), mirrored)["criteria"]["originality"]["score"] == 3  # checks still cap
