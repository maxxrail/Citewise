import type { Metadata } from "next";
import Link from "next/link";

import { Badge, Card, EmptyState, ErrorState, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { ENGINE_LABEL, ENGINES, pct } from "@/lib/format";
import type { Metrics, PromptVisibility } from "@/lib/types";

export const metadata: Metadata = { title: "Prompts & topics" };
export const dynamic = "force-dynamic";

export default async function Prompts({ params, searchParams }: PageProps<"/b/[brandId]/prompts">) {
  const { brandId } = await params;
  const { topic } = await searchParams;
  const topicId = typeof topic === "string" && /^\d+$/.test(topic) ? topic : undefined;
  const [byTopic, vis] = await Promise.all([
    api<Metrics>(`/brands/${brandId}/metrics?by=topic`),
    api<PromptVisibility>(`/brands/${brandId}/prompt-visibility${topicId ? `?topic=${topicId}` : ""}`),
  ]);
  if (!vis.ok) {
    return (
      <>
        <PageHeader title="Prompts & topics" />
        {vis.status === 409 ? <EmptyState title="No extracted scans yet" /> : <ErrorState message={vis.message} />}
      </>
    );
  }
  const labels = vis.data.topics;
  const topics = (byTopic.ok ? byTopic.data.slices : [])
    .filter((s) => s.slice !== "none")
    .sort((a, b) => a.mention_rate - b.mention_rate);
  const prompts = [...vis.data.prompts].sort((a, b) => a.mentioned_in - b.mentioned_in);
  return (
    <>
      <PageHeader
        title="Prompts & topics"
        sub="Topics are clusters of the questions buyers ask. Weakest first: that's where content helps most."
      />
      <div className="grid gap-6 xl:grid-cols-5">
        <Card title="Topics" sub="Mention rate in the latest scan" className="xl:col-span-2">
          {topics.length === 0 ? (
            <EmptyState title="No topics yet" hint="Run panel clustering for this brand." />
          ) : (
            <table className="w-full text-left text-sm">
              <caption className="sr-only">Mention rate per topic</caption>
              <thead>
                <tr className="border-b border-border text-xs uppercase tracking-wide text-muted">
                  <th scope="col" className="py-2 font-medium">Topic</th>
                  <th scope="col" className="py-2 font-medium">Answers</th>
                  <th scope="col" className="py-2 font-medium">Mention rate</th>
                </tr>
              </thead>
              <tbody>
                {topics.map((t) => {
                  const active = topicId === t.slice;
                  return (
                    <tr key={t.slice} className={`border-b border-border last:border-0 ${active ? "bg-accent-soft" : ""}`}>
                      <td className="py-2 pr-3">
                        <Link
                          href={active ? `/b/${brandId}/prompts` : `/b/${brandId}/prompts?topic=${t.slice}`}
                          className="text-accent hover:underline"
                          aria-current={active ? "true" : undefined}
                        >
                          {labels[t.slice] ?? `Topic ${t.slice}`}
                        </Link>
                      </td>
                      <td className="py-2 pr-3 tabular-nums">{t.answers}</td>
                      <td className="py-2">
                        <div className="flex items-center gap-2">
                          <div className="h-2 w-24 overflow-hidden rounded-full bg-[#eeeeee]" aria-hidden="true">
                            <div className="h-full rounded-full bg-[#257de0]" style={{ width: `${t.mention_rate * 100}%` }} />
                          </div>
                          <span className="tabular-nums">{pct(t.mention_rate)}</span>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </Card>
        <Card
          title={topicId ? `Prompts in “${labels[topicId] ?? topicId}”` : "Prompts in the latest scan"}
          sub="Which engines mention you for each prompt. Open one to read the answers."
          className="xl:col-span-3"
        >
          {prompts.length === 0 ? (
            <EmptyState title="No prompts in this topic were scanned" />
          ) : (
            <table className="w-full text-left text-sm">
              <caption className="sr-only">Brand mentions per prompt and engine</caption>
              <thead>
                <tr className="border-b border-border text-xs uppercase tracking-wide text-muted">
                  <th scope="col" className="py-2 font-medium">Prompt</th>
                  {ENGINES.map((e) => (
                    <th key={e} scope="col" className="py-2 text-center font-medium">
                      {ENGINE_LABEL[e]}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {prompts.map((p) => (
                  <tr key={p.prompt_id} className="border-b border-border last:border-0">
                    <td className="py-2 pr-3">
                      <Link href={`/b/${brandId}/prompts/${p.prompt_id}`} className="hover:text-accent hover:underline">
                        {p.text}
                      </Link>
                      {p.intent && (
                        <span className="ml-2">
                          <Badge>{p.intent}</Badge>
                        </span>
                      )}
                    </td>
                    {ENGINES.map((e) => {
                      const c = p.engines[e];
                      return (
                        <td key={e} className="py-2 text-center">
                          {!c ? (
                            <span className="text-muted">·</span>
                          ) : c.mentioned ? (
                            <Badge tone="good">{c.rank ? `#${c.rank}` : "yes"}</Badge>
                          ) : (
                            <Badge tone="neutral">no</Badge>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </>
  );
}
