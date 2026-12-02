import type { Metadata } from "next";

import { HBars } from "@/components/charts";
import { Badge, Card, ChartFrame, EmptyState, ErrorState, PageHeader, StatTile, Table } from "@/components/ui";
import { api } from "@/lib/api";
import { int, num, SERIES, usd } from "@/lib/format";
import type { EvalSuite, Usage } from "@/lib/types";

export const metadata: Metadata = { title: "Ops & evals" };
export const dynamic = "force-dynamic";

const SUITE_LABEL: Record<string, string> = {
  extract: "Mention extraction (F1)",
  intent: "Intent classifier (macro-F1)",
  retrieval: "KB retrieval (recall@5)",
  factcheck: "FactCheck verifier (accuracy)",
  content: "Content agent (quality)",
  redteam: "Red-team (pass rate)",
};

export default async function Ops() {
  const [usage, evals] = await Promise.all([
    api<Usage>(`/ops/llm-usage?days=90&group_by=purpose`),
    api<{ suites: EvalSuite[] }>(`/ops/evals`),
  ]);
  const mock = evals.ok && evals.data.suites.some((s) => s.mode === "mock");
  return (
    <>
      <PageHeader title="Ops & evals" sub="What Citewise's own LLM calls cost, and how good each component is." />
      {!usage.ok ? (
        <ErrorState message={usage.message} />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <StatTile label="LLM calls (90 days)" value={int(usage.data.total.calls)} detail={`${int(usage.data.total.failed)} failed`} />
            <StatTile label="Cost" value={usd(usage.data.total.cost_usd)} detail={mock ? "Estimated at live prices; mock calls cost nothing" : "Estimated from token counts"} />
            <StatTile label="Tokens in" value={int(usage.data.total.tokens_in)} />
            <StatTile label="Tokens out" value={int(usage.data.total.tokens_out)} />
          </div>
          <Card title="Cost by purpose" sub="Every call is recorded in llm_calls" className="mt-6">
            {usage.data.rows.length === 0 ? (
              <EmptyState title="No LLM calls recorded yet" />
            ) : (
              <ChartFrame
                label="LLM cost by purpose"
                table={
                  <Table
                    caption="LLM usage by purpose"
                    head={["Purpose", "Calls", "Failed", "Cost", "p50 latency", "p95 latency"]}
                    rows={usage.data.rows.map((r) => [
                      <code key="p">{r.purpose}</code>,
                      int(r.calls),
                      int(r.failed),
                      usd(r.cost_usd),
                      `${int(r.latency_p50_ms)} ms`,
                      `${int(r.latency_p95_ms)} ms`,
                    ])}
                  />
                }
              >
                <HBars percent={false} data={usage.data.rows.slice(0, 10).map((r) => ({ label: r.purpose ?? "?", value: Number(r.cost_usd.toFixed(4)), color: SERIES[0] }))} />
              </ChartFrame>
            )}
          </Card>
        </>
      )}
      <Card title="Latest eval scores" sub="0–100 per suite; CI fails a pull request that drops a gated metric more than 2 points below baseline" className="mt-6">
        {!evals.ok ? (
          <ErrorState message={evals.message} />
        ) : evals.data.suites.length === 0 ? (
          <EmptyState title="No eval runs stored" hint="citewise eval run --suite all" />
        ) : (
          <Table
            caption="Eval scores"
            head={["Suite", "Score", "Baseline", "Cases", "Mode", "Run"]}
            rows={evals.data.suites.map((s) => [
              SUITE_LABEL[s.suite] ?? s.suite,
              <strong key="s">{num(s.score, 1)}</strong>,
              s.baseline == null ? "–" : num(s.baseline, 1),
              s.n_cases,
              <Badge key="m" tone={s.mode === "live" ? "accent" : "neutral"}>{s.mode}</Badge>,
              new Date(s.created_at).toISOString().slice(0, 10),
            ])}
          />
        )}
      </Card>
    </>
  );
}
