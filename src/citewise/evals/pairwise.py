"""Pairwise LLM judge for experiments: which of two pages for the same case is better?

Absolute 1-5 scores compress (most decent pages get 4s); a forced comparison separates
close variants better. LLM judges prefer whichever answer they read first, so the order
is randomised per case (seeded, so reruns agree) and the share of first-position wins is
reported: far from 50% on a balanced set means the bias survived.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from citewise.providers.base import ChatProvider
from citewise.services.prompt_library import render
from citewise.services.structured import complete_structured


class PairwiseOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence: str = Field(description="Specific differences, before the verdict.")
    winner: Literal["A", "B", "tie"]


@dataclass
class PairVerdict:
    case_id: str
    winner: str  # "control" | "treatment" | "tie" | "error"
    shown_first: str  # which arm was shown as A
    evidence: str = ""


def compare(
    chat: ChatProvider,
    *,
    model: str,
    case_id: str,
    brief: dict,
    passages: list[dict],
    control: str,
    treatment: str,
    seed: int = 0,
) -> PairVerdict:
    swap = random.Random(f"{seed}:{case_id}").random() < 0.5
    a, b = (treatment, control) if swap else (control, treatment)
    first = "treatment" if swap else "control"
    prompt = render("evals/pairwise", "v1", brief=brief, passages=passages, a=a, b=b)
    out = complete_structured(
        chat, prompt.messages, PairwiseOut, model=model, purpose="eval.pairwise"
    )
    if out is None:
        return PairVerdict(case_id, "error", first)
    if out.winner == "tie":
        return PairVerdict(case_id, "tie", first, out.evidence)
    a_arm, b_arm = ("treatment", "control") if swap else ("control", "treatment")
    return PairVerdict(case_id, a_arm if out.winner == "A" else b_arm, first, out.evidence)


def summarise(verdicts: list[PairVerdict]) -> dict[str, float | int | None]:
    decided = [v for v in verdicts if v.winner in ("control", "treatment")]
    first_wins = sum(v.winner == v.shown_first for v in decided)
    n = len(verdicts) or 1
    return {
        "n": len(verdicts),
        "treatment_wins": sum(v.winner == "treatment" for v in verdicts),
        "control_wins": sum(v.winner == "control" for v in verdicts),
        "ties": sum(v.winner == "tie" for v in verdicts),
        "errors": sum(v.winner == "error" for v in verdicts),
        "treatment_win_rate": round(sum(v.winner == "treatment" for v in verdicts) / n, 3),
        "decided": len(decided),
        "first_position_win_share": round(first_wins / len(decided), 3) if decided else None,
    }
