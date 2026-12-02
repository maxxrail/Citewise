import type { Metadata } from "next";

import { HBars } from "@/components/charts";
import { Card, ChartFrame, EmptyState, ErrorState, PageHeader, StatTile, Table } from "@/components/ui";
import { api } from "@/lib/api";
import { int, pct, SERIES } from "@/lib/format";
import type { Metrics } from "@/lib/types";

export const metadata: Metadata = { title: "Citations" };
export const dynamic = "force-dynamic";

export default async function Citations({ params }: PageProps<"/b/[brandId]/citations">) {
  const { brandId } = await params;
  const res = await api<Metrics>(`/brands/${brandId}/metrics`);
  if (!res.ok || !res.data.citations) {
    return (
      <>
        <PageHeader title="Citations" />
        {!res.ok && res.status !== 409 ? <ErrorState message={res.message} /> : <EmptyState title="No extracted scans yet" />}
      </>
    );
  }
  const c = res.data.citations;
  return (
    <>
      <PageHeader title="Citations" sub="The sources answer engines cite. Getting onto these pages is how you get into the answers." />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3">
        <StatTile label="Citations in the latest scan" value={int(c.total)} />
        <StatTile label="Your own domain" value={pct(c.own_domain_share, 1)} detail="Share of all citations pointing at your site" />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        {(
          [
            ["Cited in answers that mention you", c.top_with_brand, SERIES[0]],
            ["Cited in answers that skip you", c.top_without_brand, SERIES[1]],
          ] as const
        ).map(([title, rows, color]) => (
          <Card key={title} title={title} sub="Top domains by share of citations">
            {rows.length === 0 ? (
              <EmptyState title="No citations" />
            ) : (
              <ChartFrame
                label={title}
                table={<Table caption={title} head={["Domain", "Citations", "Share"]} rows={rows.map((d) => [d.domain, d.citations, pct(d.share, 1)])} />}
              >
                <HBars max={Math.min(1, Math.max(...rows.map((d) => d.share)) * 1.15)} data={rows.slice(0, 10).map((d) => ({ label: d.domain, value: d.share, color }))} />
              </ChartFrame>
            )}
          </Card>
        ))}
      </div>
    </>
  );
}
