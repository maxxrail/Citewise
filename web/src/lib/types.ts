// Response shapes for the API endpoints that return plain dicts (the generated
// api-types.ts covers the endpoints with Pydantic response models).

export interface Slice {
  slice: string;
  answers: number;
  mentioned: number;
  mention_rate: number;
  mention_rate_ci: [number, number];
  share_of_voice: number;
  share_of_voice_ci: [number, number];
  avg_rank: number | null;
  top3_rate: number | null;
  recommendation_rate: number;
  net_sentiment: number | null;
  avg_sentiment: number | null;
  visibility_score: number;
  small_sample: boolean;
}

export interface DomainShare {
  domain: string;
  citations: number;
  share: number;
}

export interface Metrics {
  brand_id: number;
  by: string;
  slices: Slice[];
  citations: null | {
    total: number;
    own_domain_share: number;
    top_with_brand: DomainShare[];
    top_without_brand: DomainShare[];
  };
}

export interface RunRow {
  run_id: number;
  created_at: string;
  status: string;
  engines: string[];
  answers: number;
  cost_usd: number;
  mode: string;
}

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

export interface EngineCell {
  ok: boolean;
  mentioned: boolean;
  rank: number | null;
  answer_id: number;
}

export interface PromptRow {
  prompt_id: number;
  text: string;
  intent: string | null;
  topic_id: number | null;
  engines: Record<string, EngineCell>;
  mentioned_in: number;
}

export interface PromptVisibility {
  run_id: number;
  topics: Record<string, string>;
  prompts: PromptRow[];
}

export interface AnswerMention {
  entity: string;
  canonical: string;
  type: string;
  is_brand: boolean;
  rank: number | null;
  sentiment: string;
  recommended: boolean;
}

export interface AnswerCitation {
  url: string;
  domain: string;
  title: string | null;
  position: number;
}

export interface PromptAnswers {
  run_id: number;
  prompt: { id: number; text: string; intent: string | null; topic_id: number | null };
  brand: { name: string; aliases: string[]; domain: string };
  answers: {
    id: number;
    engine: string;
    model: string;
    ok: boolean;
    text: string;
    extracted: boolean;
    mentions: AnswerMention[];
    citations: AnswerCitation[];
  }[];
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

export interface EvalSuite {
  suite: string;
  main_metric: string;
  score: number;
  mode: string;
  n_cases: number;
  cost_usd: number;
  created_at: string;
  baseline: number | null;
  metrics: Record<string, number | string | boolean | null>;
}
