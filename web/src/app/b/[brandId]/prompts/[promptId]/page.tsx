import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import type { ReactNode } from "react";

import { Badge, Card, ErrorState, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { ENGINE_COLOR, ENGINE_LABEL, safeHref } from "@/lib/format";
import type { AnswerMention, PromptAnswers } from "@/lib/types";

export const metadata: Metadata = { title: "Prompt answers" };
export const dynamic = "force-dynamic";

/** Wrap every occurrence of the brand (and named rivals) in <mark>, case-insensitively.
 * Plain string matching on the names extraction found, so it never invents a highlight. */
function highlight(text: string, brandTerms: string[], rivalTerms: string[]): ReactNode[] {
  const terms = [...new Set([...brandTerms, ...rivalTerms].filter((t) => t.length > 1))].sort((a, b) => b.length - a.length);
  if (!terms.length) return [text];
  const escaped = terms.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const re = new RegExp(`(?<![\\w])(${escaped.join("|")})(?![\\w])`, "gi");
  const brandSet = new Set(brandTerms.map((t) => t.toLowerCase()));
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(re)) {
    const i = m.index ?? 0;
    if (i > last) out.push(text.slice(last, i));
    const isBrand = brandSet.has(m[0].toLowerCase());
    out.push(
      <mark key={i} className={isBrand ? "brand-hit" : "rival-hit"}>
        {m[0]}
      </mark>,
    );
    last = i + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

function MentionList({ mentions }: { mentions: AnswerMention[] }) {
  if (!mentions.length) return <p className="text-sm text-muted">No brands named.</p>;
  return (
    <ol className="flex flex-wrap gap-1.5">
      {mentions.map((m) => (
        <li key={m.canonical}>
          <Badge tone={m.is_brand ? "accent" : m.type === "unknown" ? "warn" : "neutral"}>
            {m.rank ? `#${m.rank} ` : ""}
            {m.canonical}
            {m.recommended ? " · recommended" : ""}
          </Badge>
        </li>
      ))}
    </ol>
  );
}

export default async function PromptDetail({ params }: PageProps<"/b/[brandId]/prompts/[promptId]">) {
  const { brandId, promptId } = await params;
  if (!/^\d+$/.test(brandId) || !/^\d+$/.test(promptId)) notFound();
  const res = await api<PromptAnswers>(`/brands/${brandId}/prompts/${promptId}/answers`);
  if (!res.ok) return <ErrorState message={res.message} />;
  const { prompt, brand, answers } = res.data;
  const brandTerms = [brand.name, ...brand.aliases];
  return (
    <>
      <p className="mb-2 text-sm">
        <Link href={`/b/${brandId}/prompts`} className="text-accent hover:underline">
          ← Prompts & topics
        </Link>
      </p>
      <PageHeader
        title={`“${prompt.text}”`}
        sub={`Each engine's answer in scan ${res.data.run_id}. ${brand.name} is highlighted; other brands are shaded.`}
      />
      <div className="grid gap-6 lg:grid-cols-2">
        {answers.map((a) => {
          const rivals = a.mentions.filter((m) => !m.is_brand).flatMap((m) => [m.entity, m.canonical]);
          const mentioned = a.mentions.some((m) => m.is_brand);
          return (
            <Card key={a.id}>
              <article aria-labelledby={`engine-${a.id}`}>
                <header className="flex items-center justify-between gap-2">
                  <h2 id={`engine-${a.id}`} className="flex items-center gap-2 font-semibold">
                    <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: ENGINE_COLOR[a.engine] }} aria-hidden="true" />
                    {ENGINE_LABEL[a.engine] ?? a.engine}
                    <span className="text-xs font-normal text-muted">{a.model}</span>
                  </h2>
                  <Badge tone={mentioned ? "good" : "bad"}>{mentioned ? `${brand.name} mentioned` : `${brand.name} missing`}</Badge>
                </header>
                <div className="mt-3 max-h-80 overflow-y-auto whitespace-pre-wrap text-sm leading-relaxed">
                  {a.ok ? highlight(a.text.replace(/\*\*/g, ""), brandTerms, rivals) : <span className="text-muted">This engine call failed.</span>}
                </div>
                <div className="mt-4">
                  <h3 className="text-xs font-medium uppercase tracking-wide text-muted">Brands named, in order</h3>
                  <div className="mt-1.5">
                    <MentionList mentions={a.mentions} />
                  </div>
                </div>
                <div className="mt-4">
                  <h3 className="text-xs font-medium uppercase tracking-wide text-muted">Sources cited ({a.citations.length})</h3>
                  {a.citations.length === 0 ? (
                    <p className="mt-1 text-sm text-muted">No citations.</p>
                  ) : (
                    <ol className="mt-1.5 space-y-1 text-sm">
                      {a.citations.map((c) => (
                        <li key={c.position} className="truncate">
                          <span className="text-muted">{c.position}. </span>
                          {safeHref(c.url) ? (
                            <a href={safeHref(c.url)} target="_blank" rel="noreferrer noopener" className="text-accent hover:underline">
                              {c.title || c.domain}
                            </a>
                          ) : (
                            <span>{c.title || c.domain}</span>
                          )}
                          <span className="text-muted"> · {c.domain}</span>
                        </li>
                      ))}
                    </ol>
                  )}
                </div>
              </article>
            </Card>
          );
        })}
      </div>
    </>
  );
}
