import type { components } from "./api-types";

type S = components["schemas"];

// Generated from the API's OpenAPI schema (scripts/export_openapi.py + npm run gen:api):
// a renamed field breaks the web typecheck instead of a page in production.
export type Slice = S["SliceOut"];
export type DomainShare = S["DomainShareOut"];
export type Metrics = S["MetricsOut"];
export type RunRow = S["RunRow"];
export type EngineCell = S["EngineCell"];
export type PromptRow = S["PromptRow"];
export type PromptVisibility = S["PromptVisibilityOut"];
export type AnswerMention = S["AnswerMention"];
export type AnswerCitation = S["AnswerCitation"];
export type PromptAnswers = S["PromptAnswersOut"];
export type EvalSuite = S["EvalSuiteOut"];

// Hand-written below: endpoints from Modules 3-7 that still return plain dicts.
export interface Competitor {
  canonical: string;
  entity_type: string;
  answers_mentioning: number;
  mention_rate: number;
  avg_rank: number | null;
  avg_sentiment: number | null;
  recommendation_rate: number;
  emerging: boolean;
}







export interface FactcheckItem {
  id: number;
  engine: string;
  prompt: string;
  claim: string;
  type: string;
  verdict: string;
  evidence_quote: string | null;
  rationale: string;
  source_url: string | null;
  source_domain: string | null;
  source_title: string | null;
  source_confidence: string | null;
  source_reason: string | null;
}

export interface Factcheck {
  brand_id: number;
  run_id: number;
  claims: number;
  verdicts: Record<string, number>;
  by_engine: Record<string, Record<string, number>>;
  top_sources: { domain: string; contradicted_claims: number }[];
  items: FactcheckItem[];
}

export interface Opportunity {
  id: number;
  kind: "gap" | "citation" | "fact_fix";
  title: string;
  reason: string;
  score: number;
  impact: number;
  confidence: number;
  suggested_format: string;
  status: string;
}

export interface ContentSummary {
  id: number;
  brand_id: number;
  status: string;
  title: string;
  format: string;
  versions: number;
  loops: number;
  score: number | null;
  passed: boolean | null;
  error: string | null;
  updated_at: string;
}

export interface Criterion {
  score: number;
  judge: number;
  cap: number;
  passed: boolean;
  issues: string[];
  rationale: string;
}

export interface ContentDetail extends ContentSummary {
  current: null | {
    version: number;
    kind: string;
    markdown: string;
    note: string | null;
    checks: { guardrails: Record<string, boolean>; words: number; word_limit: number };
    scores: { criteria: Record<string, Criterion>; overall: number; passed: boolean; guardrails_ok: boolean };
  };
  history: {
    version: number;
    kind: string;
    overall: number | null;
    criteria: Record<string, number>;
    guardrails_ok: boolean | null;
    feedback: { source: string; comment?: string; issues?: string[] }[];
    markdown: string;
  }[];
  reviews: { action: string; comment: string; created_at: string }[];
}

export interface CrawlReport {
  brand: string;
  window: [string, string] | null;
  bot_hits: number;
  by_category: Record<string, number>;
  by_bot: { bot: string; vendor: string; category: string; hits: number; verified: number; unverified: number; spoofed: number }[];
  by_bot_day: { day: string; bot: string; hits: number }[];
  top_paths: { path: string; hits: number; bots: number }[];
  errors: { bot: string; "4xx": number; "5xx": number; error_rate: number }[];
  spoofed: { bot: string; ip: string; hits: number }[];
  crawled_not_cited: { path: string; crawls: number }[];
  cited_rarely_crawled: { path: string; citations: number; crawls: number }[];
  cited_paths: number;
  domain_only_citations: number;
  referral_sessions: number;
  referrals_by_product: Record<string, number>;
  referral_landing: { path: string; sessions: number }[];
}

export interface UsageRow {
  purpose?: string;
  model?: string;
  day?: string;
  calls: number;
  failed: number;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  latency_p50_ms: number;
  latency_p95_ms: number;
}

export interface Usage {
  days: number;
  total: UsageRow;
  rows: UsageRow[];
}
