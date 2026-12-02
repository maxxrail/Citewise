import type { Metadata } from "next";

import { Badge, Card, EmptyState, ErrorState, PageHeader, StatTile, Table } from "@/components/ui";
import { api } from "@/lib/api";
import { ENGINE_LABEL, int, safeHref } from "@/lib/format";
import type { Factcheck } from "@/lib/types";

export const metadata: Metadata = { title: "FactCheck" };
export const dynamic = "force-dynamic";

export default async function FactcheckPage({ params }: PageProps<"/b/[brandId]/factcheck">) {
  const { brandId } = await params;
  const res = await api<Factcheck>(`/brands/${brandId}/factcheck`);
  if (!res.ok) {
    return (
      <>
        <PageHeader title="FactCheck" />
        {res.status === 404 || res.status === 409 ? (
          <EmptyState title="No fact-checked scan yet" hint="Ingest the brand's knowledge base and run citewise factcheck run." />
        ) : (
          <ErrorState message={res.message} />
        )}
      </>
    );
  }
  const f = res.data;
  const wrong = f.items.filter((i) => i.verdict === "contradicted");
  return (
    <>
      <PageHeader
        title="FactCheck"
        sub={`Claims the engines made about you in scan ${f.run_id}, checked against your knowledge base.`}
      />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatTile label="Claims checked" value={int(f.claims)} />
        <StatTile label="Contradicted" value={int(f.verdicts.contradicted ?? 0)} detail="The knowledge base says otherwise" />
        <StatTile label="Supported" value={int(f.verdicts.supported ?? 0)} />
        <StatTile label="Not in knowledge base" value={int(f.verdicts.not_in_kb ?? 0)} detail="Can't be confirmed either way" />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title="Wrong claims by engine">
          <Table
            caption="Verdicts by engine"
            head={["Engine", "Contradicted", "Supported"]}
            rows={Object.entries(f.by_engine).map(([e, v]) => [ENGINE_LABEL[e] ?? e, v.contradicted ?? 0, v.supported ?? 0])}
          />
        </Card>
        <Card title="Likely sources of wrong claims" sub="Pages the engine cited next to the wrong claim" className="lg:col-span-2">
          {f.top_sources.length === 0 ? (
            <EmptyState title="No sources attributed" />
          ) : (
            <Table
              caption="Likely sources"
              head={["Domain", "Wrong claims"]}
              rows={f.top_sources.map((s) => [s.domain, s.contradicted_claims])}
            />
          )}
        </Card>
      </div>
      <h2 className="mt-8 mb-3 text-lg font-semibold">Contradicted claims ({wrong.length})</h2>
      {wrong.length === 0 ? (
        <EmptyState title="Nothing contradicted" hint="Every checkable claim matched the knowledge base." />
      ) : (
        <ul className="space-y-4">
          {wrong.map((i) => (
            <li key={i.id}>
              <Card>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="bad">contradicted</Badge>
                  <Badge>{ENGINE_LABEL[i.engine] ?? i.engine}</Badge>
                  <Badge>{i.type}</Badge>
                </div>
                <p className="mt-3 font-medium">“{i.claim}”</p>
                <p className="mt-1 text-sm text-muted">Asked: {i.prompt}</p>
                {i.evidence_quote && (
                  <blockquote className="mt-3 border-l-2 border-[#0aac23] pl-3 text-sm">
                    <span className="block text-xs font-medium uppercase tracking-wide text-muted">Your knowledge base says</span>
                    {i.evidence_quote}
                  </blockquote>
                )}
                {i.source_domain && (
                  <p className="mt-3 text-sm">
                    <span className="text-muted">Likely source: </span>
                    {safeHref(i.source_url) ? (
                      <a href={safeHref(i.source_url)} target="_blank" rel="noreferrer noopener" className="text-accent hover:underline">
                        {i.source_title || i.source_domain}
                      </a>
                    ) : (
                      i.source_domain
                    )}
                    {i.source_confidence && <span className="text-muted"> · {i.source_confidence} confidence</span>}
                  </p>
                )}
              </Card>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
