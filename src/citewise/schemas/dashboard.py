"""Response models for the endpoints the dashboard reads (Module 8). They exist so the
OpenAPI schema describes these responses and `openapi-typescript` generates the web
client's types from it: a field renamed here fails the web typecheck, not production."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class SliceOut(BaseModel):
    slice: str
    answers: int
    mentioned: int
    mention_rate: float
    mention_rate_ci: tuple[float, float]
    share_of_voice: float | None  # None when nothing tracked was mentioned
    share_of_voice_ci: tuple[float, float] | None
    avg_rank: float | None
    top3_rate: float | None
    recommendation_rate: float
    net_sentiment: float | None
    avg_sentiment: float | None
    position_score: float
    visibility_score: float
    small_sample: bool
    coverage: float
    llm_ok_share: float


class DomainShareOut(BaseModel):
    domain: str
    citations: int
    share: float


class CitationsOut(BaseModel):
    total: int
    own_domain_share: float
    top_with_brand: list[DomainShareOut]
    top_without_brand: list[DomainShareOut]


class MetricsOut(BaseModel):
    brand_id: int
    by: str
    filters: dict[str, Any]
    slices: list[SliceOut]
    citations: CitationsOut | None


class EngineCell(BaseModel):
    ok: bool
    mentioned: bool
    rank: int | None
    answer_id: int


class PromptRow(BaseModel):
    prompt_id: int
    text: str
    intent: str | None
    topic_id: int | None
    engines: dict[str, EngineCell]
    mentioned_in: int


class PromptVisibilityOut(BaseModel):
    run_id: int
    topics: dict[str, str]
    prompts: list[PromptRow]


class AnswerMention(BaseModel):
    entity: str
    canonical: str
    type: str
    is_brand: bool
    rank: int | None
    sentiment: str
    recommended: bool


class AnswerCitation(BaseModel):
    url: str
    domain: str
    title: str | None
    position: int


class AnswerOut(BaseModel):
    id: int
    engine: str
    model: str
    ok: bool
    text: str
    extracted: bool
    mentions: list[AnswerMention]
    citations: list[AnswerCitation]


class PromptInfo(BaseModel):
    id: int
    text: str
    intent: str | None
    topic_id: int | None


class BrandInfo(BaseModel):
    name: str
    aliases: list[str]
    domain: str


class PromptAnswersOut(BaseModel):
    run_id: int
    prompt: PromptInfo
    brand: BrandInfo
    answers: list[AnswerOut]


class RunRow(BaseModel):
    run_id: int
    created_at: datetime
    status: str
    engines: list[str]
    answers: int
    cost_usd: float
    mode: str


class EvalSuiteOut(BaseModel):
    suite: str
    main_metric: str
    score: float
    mode: str
    n_cases: int
    cost_usd: float
    created_at: datetime
    metrics: dict[str, Any]
    baseline: float | None


class EvalsOut(BaseModel):
    suites: list[EvalSuiteOut]
