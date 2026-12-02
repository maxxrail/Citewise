import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { Badge, Card, ErrorState, PageHeader, Table } from "@/components/ui";
import { api } from "@/lib/api";
import { diffLines } from "@/lib/diff";
import { num } from "@/lib/format";
import type { ContentDetail } from "@/lib/types";

import { ReviewForm } from "../review-form";

export const metadata: Metadata = { title: "Review draft" };
export const dynamic = "force-dynamic";

const CRITERIA = ["factuality", "coverage", "tone", "aeo_structure", "originality"];
const SHORT: Record<string, string> = { factuality: "Fact", coverage: "Cover", tone: "Tone", aeo_structure: "AEO", originality: "Orig" };

export default async function ContentItemPage({ params, searchParams }: PageProps<"/b/[brandId]/content/[itemId]">) {
  const { brandId, itemId } = await params;
  const { from } = await searchParams;
  if (!/^\d+$/.test(itemId)) notFound();
  const res = await api<ContentDetail>(`/content/${itemId}`);
  if (!res.ok) return <ErrorState message={res.message} />;
  const item = res.data;
  if (String(item.brand_id) !== brandId) notFound(); // another brand's draft
  const cur = item.current;
  const versions = item.history;
  const latest = versions.at(-1);
  const fromV = Number(from) || (versions.length > 1 ? versions[versions.length - 2].version : undefined);
  const base = versions.find((v) => v.version === fromV);
  const failing = cur ? Object.entries(cur.checks.guardrails).filter(([, ok]) => !ok).map(([g]) => g.replace(/_/g, " ")) : [];
  return (
    <>
      <p className="mb-2 text-sm">
        <Link href={`/b/${brandId}/content`} className="text-accent hover:underline">
          ← Content
        </Link>
      </p>
      <PageHeader title={item.title} sub={`${item.format} · ${item.versions} versions · ${item.loops} automatic revisions`}>
        <Badge tone={item.status === "approved" ? "good" : item.status === "awaiting_approval" ? "warn" : "neutral"}>
          {item.status.replace("_", " ")}
        </Badge>
      </PageHeader>
      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          <Card title={`Version ${latest?.version ?? "–"}${base ? ` compared with v${base.version}` : ""}`} sub="Added lines in green, removed in red">
            {latest && base ? (
              <pre className="max-h-[32rem] overflow-auto whitespace-pre-wrap text-sm leading-relaxed">
                {diffLines(base.markdown, latest.markdown).map((l, i) => (
                  <div
                    key={i}
                    className={l.kind === "add" ? "bg-[#e7f6ea] text-[#0b4d17]" : l.kind === "del" ? "bg-[#fdecec] text-[#8a1c1c] line-through" : ""}
                  >
                    <span aria-hidden="true" className="mr-2 select-none text-muted">
                      {l.kind === "add" ? "+" : l.kind === "del" ? "−" : " "}
                    </span>
                    <span className="sr-only">{l.kind === "add" ? "added: " : l.kind === "del" ? "removed: " : ""}</span>
                    {l.text || " "}
                  </div>
                ))}
              </pre>
            ) : (
              <pre className="max-h-[32rem] overflow-auto whitespace-pre-wrap text-sm leading-relaxed">{cur?.markdown}</pre>
            )}
            {versions.length > 2 && (
              <nav aria-label="Compare with" className="mt-3 flex flex-wrap gap-2 text-sm">
                <span className="text-muted">Compare with:</span>
                {versions.slice(0, -1).map((v) => (
                  <Link
                    key={v.version}
                    href={`?from=${v.version}`}
                    aria-current={v.version === fromV ? "true" : undefined}
                    className={v.version === fromV ? "font-medium text-accent" : "text-accent hover:underline"}
                  >
                    v{v.version} ({v.kind})
                  </Link>
                ))}
              </nav>
            )}
          </Card>
          {cur?.note && (
            <Card title="Why this should help">
              <p className="text-sm">{cur.note}</p>
            </Card>
          )}
        </div>
        <div className="space-y-6">
          {item.status === "awaiting_approval" && (
            <Card title="Your review">
              <ReviewForm itemId={item.id} brandId={Number(brandId)} blocked={failing.length ? `guardrail failed (${failing.join(", ")})` : null} />
            </Card>
          )}
          <Card title="Rubric scores" sub="LLM judge, capped by automatic checks (1–5)">
            <Table
              caption="Rubric scores per version"
              head={["Ver.", ...CRITERIA.map((c) => <abbr key={c} title={c.replace("_", " ")}>{SHORT[c]}</abbr>), "All"]}
              rows={versions.map((v) => [
                `v${v.version}`,
                ...CRITERIA.map((c) => v.criteria[c] ?? "–"),
                <strong key="o">{num(v.overall, 1)}</strong>,
              ])}
            />
          </Card>
          {cur && (
            <Card title="Guardrails">
              <ul className="space-y-1 text-sm">
                {Object.entries(cur.checks.guardrails).map(([g, ok]) => (
                  <li key={g} className="flex items-center justify-between">
                    <span>{g.replace(/_/g, " ")}</span>
                    <Badge tone={ok ? "good" : "bad"}>{ok ? "pass" : "fail"}</Badge>
                  </li>
                ))}
              </ul>
              <p className="mt-3 text-xs text-muted">
                {cur.checks.words} words (limit {cur.checks.word_limit})
              </p>
            </Card>
          )}
          {item.reviews.length > 0 && (
            <Card title="Review history">
              <ul className="space-y-2 text-sm">
                {item.reviews.map((r, i) => (
                  <li key={i}>
                    <Badge tone={r.action === "approve" ? "good" : "bad"}>{r.action}</Badge>{" "}
                    <span className="text-muted">{r.comment}</span>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
