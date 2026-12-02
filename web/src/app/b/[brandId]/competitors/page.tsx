import type { Metadata } from "next";

import { HBars } from "@/components/charts";
import { Badge, Card, ChartFrame, EmptyState, ErrorState, Legend, PageHeader, Table } from "@/components/ui";
import { api } from "@/lib/api";
import { num, pct, SERIES } from "@/lib/format";
import type { Brand } from "@/lib/api";
import type { Competitor, Metrics } from "@/lib/types";

export const metadata: Metadata = { title: "Competitors" };
export const dynamic = "force-dynamic";

const NEUTRAL = "#9a9a9a";

export default async function Competitors({ params }: PageProps<"/b/[brandId]/competitors">) {
  const { brandId } = await params;
  const [rows, metrics, brand] = await Promise.all([
    api<Competitor[]>(`/brands/${brandId}/competitors`),
    api<Metrics>(`/brands/${brandId}/metrics`),
    api<Brand[]>(`/brands`),
  ]);
  if (!rows.ok) {
    return (
      <>
        <PageHeader title="Competitors" />
        {rows.status === 409 ? <EmptyState title="No extracted scans yet" /> : <ErrorState message={rows.message} />}
      </>
    );
  }
  const name = brand.ok ? (brand.data.find((b) => String(b.id) === brandId)?.name ?? "You") : "You";
  const own = metrics.ok ? metrics.data.slices[0] : undefined;
  // Share of voice, as the API defines it: mentions / mentions of you + tracked
  // competitors, so "you" here equals the Overview tile. Emerging companies are listed
  // separately: they aren't part of the tracked set until you add them.
  const tracked = rows.data.filter((r) => !r.emerging);
  const total = tracked.reduce((acc, r) => acc + r.answers_mentioning, 0) + (own?.mentioned ?? 0);
  const board = [
    ...(own ? [{ label: `${name} (you)`, value: own.mentioned / Math.max(1, total), you: true, emerging: false }] : []),
    ...tracked.map((r) => ({ label: r.canonical, value: r.answers_mentioning / Math.max(1, total), you: false, emerging: false })),
  ]
    .sort((a, b) => b.value - a.value)
    .slice(0, 12);
  const emerging = rows.data.filter((r) => r.emerging);
  return (
    <>
      <PageHeader title="Competitors" sub="Who the engines name instead of you, including companies you don't track yet." />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Share of voice" sub="Mentions ÷ mentions of you and your tracked competitors, latest scan">
          {board.length === 0 ? (
            <EmptyState title="No brands mentioned" />
          ) : (
            <ChartFrame
              label="Share of voice leaderboard"
              table={
                <Table
                  caption="Share of voice"
                  head={["Brand", "Share of voice"]}
                  rows={board.map((b) => [b.label + (b.emerging ? " (emerging)" : ""), pct(b.value, 1)])}
                />
              }
            >
              <Legend
                items={[
                  { label: name, color: SERIES[0] },
                  { label: "Competitors", color: NEUTRAL },
                ]}
              />
              <HBars max={Math.min(1, Math.max(...board.map((b) => b.value)) * 1.15)} data={board.map((b) => ({ label: b.label, value: b.value, color: b.you ? SERIES[0] : NEUTRAL }))} />
            </ChartFrame>
          )}
        </Card>
        <Card title="Emerging competitors" sub="Named by engines, not in your tracked list">
          {emerging.length === 0 ? (
            <EmptyState title="None found" hint="Every company the engines named is already tracked." />
          ) : (
            <ul className="space-y-2">
              {emerging.slice(0, 12).map((e) => (
                <li key={e.canonical} className="flex items-center justify-between text-sm">
                  <span className="flex items-center gap-2">
                    {e.canonical} <Badge tone="warn">emerging</Badge>
                  </span>
                  <span className="tabular-nums text-muted">{e.answers_mentioning} answers</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      <Card title="All named brands" className="mt-6">
        <Table
          caption="Competitor metrics"
          head={["Brand", "Answers", "Mention rate", "Avg rank", "Sentiment", "Recommended"]}
          rows={rows.data.map((r) => [
            <span key="n" className="flex items-center gap-2">
              {r.canonical} {r.emerging && <Badge tone="warn">emerging</Badge>}
            </span>,
            r.answers_mentioning,
            pct(r.mention_rate),
            num(r.avg_rank),
            r.avg_sentiment == null ? "–" : num(r.avg_sentiment, 2),
            pct(r.recommendation_rate),
          ])}
        />
      </Card>
    </>
  );
}
