import type { Metadata } from "next";

import { HBars, TrendLines, VerificationBars } from "@/components/charts";
import { Card, ChartFrame, EmptyState, ErrorState, Legend, PageHeader, StatTile, Table } from "@/components/ui";
import { api } from "@/lib/api";
import { CATEGORY_COLOR, SERIES, STATUS, day, int, pct } from "@/lib/format";
import type { CrawlReport } from "@/lib/types";

export const metadata: Metadata = { title: "Crawlers" };
export const dynamic = "force-dynamic";

const CATEGORY_LABEL: Record<string, string> = {
  training: "Training crawlers",
  search: "Search indexers",
  user: "User-triggered fetches",
  other: "Other",
};

export default async function Crawlers({ params }: PageProps<"/b/[brandId]/crawlers">) {
  const { brandId } = await params;
  const res = await api<CrawlReport>(`/brands/${brandId}/crawl/report?top=10`);
  if (!res.ok) return <ErrorState message={res.message} />;
  const r = res.data;
  if (!r.window) {
    return (
      <>
        <PageHeader title="Crawlers" />
        <EmptyState title="No server logs ingested" hint={`citewise crawl ingest "${r.brand}" access.log`} />
      </>
    );
  }
  const spoofed = r.by_bot.reduce((a, b) => a + b.spoofed, 0);
  const verified = r.by_bot.reduce((a, b) => a + b.verified, 0);
  // Daily volume per category (4 fixed series; color follows the category everywhere).
  const catOf = new Map(r.by_bot.map((b) => [b.bot, b.category]));
  // A log rarely starts at midnight or ends at 23:59: a partial first/last day would show
  // as a fake drop, so only whole days are plotted (the table lists them all).
  const allDays = [...new Set(r.by_bot_day.map((d) => d.day))].sort();
  const startsMidDay = !r.window[0].slice(11, 16).startsWith("00:0");
  const endsMidDay = r.window[1].slice(11, 13) !== "23";
  const days = allDays.filter((d, i) => !(i === 0 && startsMidDay) && !(i === allDays.length - 1 && endsMidDay));
  const daily = days.map((d) => {
    const row: Record<string, string | number> = { label: day(`${d}T00:00:00Z`) };
    for (const c of Object.keys(CATEGORY_LABEL)) row[c] = 0;
    for (const x of r.by_bot_day.filter((x) => x.day === d)) {
      const c = catOf.get(x.bot) ?? "other";
      row[c] = Number(row[c]) + x.hits;
    }
    return row;
  });
  const cats = Object.keys(CATEGORY_LABEL).filter((c) => r.by_category[c]);
  return (
    <>
      <PageHeader title="Crawlers" sub={`AI bots in your server logs, ${r.window[0].slice(0, 10)} to ${r.window[1].slice(0, 10)}. Bots are checked against the IP ranges their vendors publish.`} />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatTile label="AI bot requests" value={int(r.bot_hits)} detail="Verified + unverified" />
        <StatTile label="Verified" value={pct(verified / Math.max(1, verified + spoofed))} detail="Of bots whose vendor publishes IP ranges" />
        <StatTile label="Spoofed requests" value={int(spoofed)} detail="Bot user agent from the wrong IP" />
        <StatTile label="AI-referred visits" value={int(r.referral_sessions)} detail="People clicking through from AI answers" />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Crawl volume by day" sub="Requests per bot category, whole days only">
          <ChartFrame
            label="Daily AI crawler requests by category"
            table={<Table caption="Daily requests" head={["Day", ...cats.map((c) => CATEGORY_LABEL[c])]} rows={daily.map((d) => [d.label, ...cats.map((c) => d[c])])} />}
          >
            <Legend items={cats.map((c) => ({ label: CATEGORY_LABEL[c], color: CATEGORY_COLOR[c] }))} />
            <TrendLines data={daily} percent={false} series={cats.map((c) => ({ key: c, label: CATEGORY_LABEL[c], color: CATEGORY_COLOR[c] }))} />
          </ChartFrame>
        </Card>
        <Card title="Verified vs spoofed" sub="Top bots by requests">
          <ChartFrame
            label="Verified, unverified and spoofed requests per bot"
            table={
              <Table
                caption="Verification per bot"
                head={["Bot", "Category", "Verified", "Unverified", "Spoofed"]}
                rows={r.by_bot.map((b) => [b.bot, b.category, b.verified, b.unverified, b.spoofed])}
              />
            }
          >
            <Legend
              items={[
                { label: "Verified (IP in vendor ranges)", color: STATUS.good },
                { label: "Unverified (vendor publishes none)", color: STATUS.neutral },
                { label: "Spoofed (IP outside ranges)", color: STATUS.critical },
              ]}
            />
            <VerificationBars data={r.by_bot.slice(0, 10)} />
          </ChartFrame>
        </Card>
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Crawled but never cited" sub={`Pages AI bots read that no engine cited (${r.cited_paths} cited pages on your domain${r.domain_only_citations ? `, plus ${r.domain_only_citations} domain-only citations` : ""})`}>
          {r.crawled_not_cited.length === 0 ? (
            <EmptyState title="Every crawled page is cited" />
          ) : (
            <Table caption="Crawled but never cited" head={["Page", "Requests"]} rows={r.crawled_not_cited.map((p) => [<code key="p">{p.path}</code>, int(p.crawls)])} />
          )}
        </Card>
        <Card title="Cited but rarely crawled" sub="Engines may be answering from a stale copy">
          {r.cited_rarely_crawled.length === 0 ? (
            <EmptyState title="None" hint="Every cited page is crawled regularly." />
          ) : (
            <Table caption="Cited but rarely crawled" head={["Page", "Citations", "Requests"]} rows={r.cited_rarely_crawled.map((p) => [<code key="p">{p.path}</code>, p.citations, p.crawls])} />
          )}
        </Card>
        <Card title="Errors served to bots">
          {r.errors.length === 0 ? (
            <EmptyState title="No errors" />
          ) : (
            <Table caption="Errors served to bots" head={["Bot", "4xx", "5xx", "Error rate"]} rows={r.errors.slice(0, 8).map((e) => [e.bot, e["4xx"], e["5xx"], pct(e.error_rate, 1)])} />
          )}
        </Card>
        <Card title="AI-referred visits by landing page">
          {r.referral_landing.length === 0 ? (
            <EmptyState title="No AI referrals" />
          ) : (
            <ChartFrame
              label="AI-referred sessions by landing page"
              table={<Table caption="AI referrals" head={["Page", "Sessions"]} rows={r.referral_landing.map((l) => [l.path, l.sessions])} />}
            >
              <HBars percent={false} data={r.referral_landing.slice(0, 8).map((l) => ({ label: l.path, value: l.sessions, color: SERIES[0] }))} />
            </ChartFrame>
          )}
        </Card>
      </div>
    </>
  );
}
