import type { Metadata } from "next";
import Link from "next/link";

import { Badge, Card, EmptyState, ErrorState, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { num } from "@/lib/format";
import type { ContentSummary, Opportunity } from "@/lib/types";

export const metadata: Metadata = { title: "Content" };
export const dynamic = "force-dynamic";

const KIND: Record<string, { label: string; tone: "accent" | "warn" | "neutral" }> = {
  gap: { label: "visibility gap", tone: "accent" },
  fact_fix: { label: "fact fix", tone: "warn" },
  citation: { label: "get cited", tone: "neutral" },
};

const STATUS_TONE: Record<string, "good" | "bad" | "warn" | "neutral" | "accent"> = {
  awaiting_approval: "warn",
  approved: "good",
  rejected: "bad",
};

export default async function ContentPage({ params }: PageProps<"/b/[brandId]/content">) {
  const { brandId } = await params;
  const [opps, items] = await Promise.all([
    api<Opportunity[]>(`/brands/${brandId}/content/opportunities`),
    api<ContentSummary[]>(`/content?brand_id=${brandId}`),
  ]);
  if (!items.ok) return <ErrorState message={items.message} />;
  const queue = items.data.filter((i) => i.status === "awaiting_approval");
  const other = items.data.filter((i) => i.status !== "awaiting_approval");
  return (
    <>
      <PageHeader title="Content" sub="Pages that would close a gap or correct a wrong claim. Every draft is grounded in your knowledge base and waits for a human." />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title={`Approval queue (${queue.length})`} sub="Drafts waiting for you, then everything already reviewed">
          {queue.length === 0 && (
            <EmptyState title="Nothing to review" hint="Create a draft from an opportunity: citewise content create <id>" />
          )}
          {queue.length + other.length > 0 && (
            <ul className="divide-y divide-border">
              {[...queue, ...other].map((i) => (
                <li key={i.id} className="py-3">
                  <Link href={`/b/${brandId}/content/${i.id}`} className="font-medium hover:text-accent hover:underline">
                    {i.title}
                  </Link>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted">
                    <Badge tone={STATUS_TONE[i.status] ?? "neutral"}>{i.status.replace("_", " ")}</Badge>
                    <span>{i.format}</span>
                    <span>v{i.versions}</span>
                    <span>score {num(i.score, 1)} / 5</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Opportunities" sub="Ranked by impact × confidence">
          {!opps.ok ? (
            <ErrorState message={opps.message} />
          ) : opps.data.length === 0 ? (
            <EmptyState title="No opportunities" hint="Needs an extracted, fact-checked scan." />
          ) : (
            <ol className="divide-y divide-border">
              {opps.data.slice(0, 12).map((o) => (
                <li key={o.id} className="py-3">
                  <div className="flex items-start justify-between gap-3">
                    <p className="font-medium">{o.title}</p>
                    <span className="shrink-0 text-sm tabular-nums text-muted">{num(o.score, 1)}</span>
                  </div>
                  <p className="mt-1 text-sm text-muted">{o.reason}</p>
                  <div className="mt-1.5 flex gap-2">
                    <Badge tone={KIND[o.kind]?.tone ?? "neutral"}>{KIND[o.kind]?.label ?? o.kind}</Badge>
                    <Badge>{o.suggested_format}</Badge>
                    {o.status !== "open" && <Badge>{o.status.replace("_", " ")}</Badge>}
                  </div>
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>
    </>
  );
}
