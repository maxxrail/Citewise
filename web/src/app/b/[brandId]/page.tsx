import type { Metadata } from "next";
import Link from "next/link";

import { HBars, TrendLines } from "@/components/charts";
import { Card, ChartFrame, EmptyState, ErrorState, Legend, PageHeader, StatTile, Table } from "@/components/ui";
import { api } from "@/lib/api";
import { ENGINE_COLOR, ENGINE_LABEL, ENGINES, SERIES, day, num, pct } from "@/lib/format";
import type { Metrics, RunRow } from "@/lib/types";

export const metadata: Metadata = { title: "Overview" };
export const dynamic = "force-dynamic";

export default async function Overview({ params }: PageProps<"/b/[brandId]">) {
  const { brandId } = await params;
  const [all, byRun, byEngine, timeline] = await Promise.all([
    api<Metrics>(`/brands/${brandId}/metrics`),
    api<Metrics>(`/brands/${brandId}/metrics?by=run`),
    api<Metrics>(`/brands/${brandId}/metrics?by=engine`),
    api<RunRow[]>(`/brands/${brandId}/timeline`),
  ]);
  if (!all.ok) {
    return (
      <>
        <PageHeader title="Overview" />
        {all.status === 409 ? (
          <EmptyState title="No extracted scans for this brand yet" hint="Run a scan and extract it, or pick a demo brand in the sidebar." />
        ) : (
          <ErrorState message={all.message} />
        )}
      </>
    );
  }
  const s = all.data.slices[0];
  const runs = timeline.ok ? timeline.data : [];
  const dateOf = new Map(runs.map((r) => [String(r.run_id), r.created_at]));
  const trend = (byRun.ok ? byRun.data.slices : [])
    .map((x) => ({
      label: dateOf.has(x.slice) ? day(dateOf.get(x.slice)!) : `Run ${x.slice}`,
      order: Number(x.slice),
      mention: x.mention_rate,
      sov: x.share_of_voice,
      score: x.visibility_score,
    }))
    .sort((a, b) => a.order - b.order);
  const engines = byEngine.ok
    ? ENGINES.map((e) => byEngine.data.slices.find((x) => x.slice === e)).filter((x) => x !== undefined)
    : [];
  const latest = [...runs].reverse().find((r) => r.status === "completed" || r.status === "partial");
  return (
    <>
      <PageHeader
        title="Overview"
        sub={
          latest
            ? `Latest scan ${day(latest.created_at)} · ${s.answers} answers across ${latest.engines.length} engines · ${latest.mode} mode`
            : undefined
        }
      />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatTile label="Visibility Score" value={num(s.visibility_score, 0)} detail="0–100: mentions, rank and sentiment combined" />
        <StatTile
          label="Mention rate"
          value={pct(s.mention_rate)}
          detail={`95% CI ${pct(s.mention_rate_ci[0])}–${pct(s.mention_rate_ci[1])}`}
        />
        <StatTile label="Share of voice" value={pct(s.share_of_voice)} detail="Your mentions ÷ mentions of you + tracked competitors" />
        <StatTile
          label="Sentiment"
          value={s.avg_sentiment == null ? "–" : (s.avg_sentiment >= 0 ? "+" : "") + num(s.avg_sentiment, 2)}
          detail={`Recommended in ${pct(s.recommendation_rate)} of answers`}
        />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title="Trend over scans" sub="Weekly scans of the prompt panel" className="lg:col-span-2">
          {trend.length < 2 ? (
            <EmptyState title="One scan so far" hint="The trend appears after the second scan." />
          ) : (
            <ChartFrame
              label={`Mention rate and share of voice over ${trend.length} scans`}
              table={
                <Table
                  caption="Trend over scans"
                  head={["Scan", "Mention rate", "Share of voice", "Visibility Score"]}
                  rows={trend.map((t) => [t.label, pct(t.mention), pct(t.sov), num(t.score, 0)])}
                />
              }
            >
              <Legend
                items={[
                  { label: "Mention rate", color: SERIES[0] },
                  { label: "Share of voice", color: SERIES[1] },
                ]}
              />
              <TrendLines
                data={trend}
                series={[
                  { key: "mention", label: "Mention rate", color: SERIES[0] },
                  { key: "sov", label: "Share of voice", color: SERIES[1] },
                ]}
              />
            </ChartFrame>
          )}
        </Card>
        <Card title="Mention rate by engine" sub="Same prompts, four answer engines">
          {engines.length === 0 ? (
            <EmptyState title="No engine data" />
          ) : (
            <ChartFrame
              label="Mention rate by engine"
              table={
                <Table
                  caption="Mention rate by engine"
                  head={["Engine", "Mention rate", "Share of voice", "Answers"]}
                  rows={engines.map((e) => [ENGINE_LABEL[e.slice] ?? e.slice, pct(e.mention_rate), pct(e.share_of_voice), e.answers])}
                />
              }
            >
              <HBars
                data={engines.map((e) => ({
                  label: ENGINE_LABEL[e.slice] ?? e.slice,
                  value: e.mention_rate,
                  color: ENGINE_COLOR[e.slice] ?? SERIES[7],
                }))}
              />
            </ChartFrame>
          )}
        </Card>
      </div>

      <div className="mt-6 grid gap-6 md:grid-cols-3">
        {[
          { href: "prompts", title: "Which prompts miss you?", body: "Topic-by-topic visibility, and each engine's actual answer." },
          { href: "factcheck", title: "What do engines get wrong?", body: "Claims checked against your knowledge base, with the likely source." },
          { href: "content", title: "What to publish next", body: "Ranked opportunities and grounded drafts waiting for approval." },
        ].map((l) => (
          <Link key={l.href} href={`/b/${brandId}/${l.href}`} className="rounded-xl border border-border bg-surface p-5 hover:border-accent">
            <p className="font-medium">{l.title}</p>
            <p className="mt-1 text-sm text-muted">{l.body}</p>
          </Link>
        ))}
      </div>
    </>
  );
}
