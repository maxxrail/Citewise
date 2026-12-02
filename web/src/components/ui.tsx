import type { ReactNode } from "react";

export function PageHeader({ title, sub, children }: { title: string; sub?: ReactNode; children?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {sub && <p className="mt-1 text-sm text-muted">{sub}</p>}
      </div>
      {children}
    </header>
  );
}

export function Card({ title, sub, children, className = "" }: {
  title?: string;
  sub?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-xl border border-border bg-surface p-5 ${className}`}>
      {title && <h2 className="text-base font-semibold">{title}</h2>}
      {sub && <p className="mt-0.5 text-sm text-muted">{sub}</p>}
      <div className={title || sub ? "mt-4" : ""}>{children}</div>
    </section>
  );
}

/** A headline number. Not a chart: one value doesn't need axes. */
export function StatTile({ label, value, detail }: { label: string; value: string; detail?: ReactNode }) {
  return (
    <div className="rounded-xl border border-border bg-surface p-5">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 text-3xl font-semibold tabular-nums tracking-tight">{value}</p>
      {detail && <p className="mt-1 text-xs text-muted">{detail}</p>}
    </div>
  );
}

export function EmptyState({ title, hint }: { title: string; hint?: ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-border bg-surface p-8 text-center">
      <p className="font-medium">{title}</p>
      {hint && <p className="mt-1 text-sm text-muted">{hint}</p>}
    </div>
  );
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div role="alert" className="rounded-xl border border-[#f3c1c1] bg-[#fff5f5] p-5 text-sm text-[#8a1c1c]">
      {message}
    </div>
  );
}

export function Badge({ children, tone = "neutral" }: {
  children: ReactNode;
  tone?: "neutral" | "good" | "bad" | "accent" | "warn";
}) {
  const tones = {
    neutral: "bg-[#f1f1f1] text-[#3d3d3d]",
    good: "bg-[#e7f6ea] text-[#0b5d1a]",
    bad: "bg-[#fdecec] text-[#a1191a]",
    warn: "bg-[#fff4dc] text-[#7a4b00]",
    accent: "bg-accent-soft text-accent",
  };
  return <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${tones[tone]}`}>{children}</span>;
}

/** Every chart ships with its data as a table (dataviz relief rule: some series colors sit
 * below 3:1 on white, and screen-reader users need the numbers anyway). */
export function ChartFrame({ label, table, children }: { label: string; table: ReactNode; children: ReactNode }) {
  return (
    <figure>
      <div role="img" aria-label={label}>
        {children}
      </div>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-accent">View as table</summary>
        <div className="mt-2 overflow-x-auto">{table}</div>
      </details>
    </figure>
  );
}

export function Table({ head, rows, caption }: { head: ReactNode[]; rows: ReactNode[][]; caption?: string }) {
  return (
    <div className="overflow-x-auto">
    <table className="w-full text-left text-sm">
      {caption && <caption className="sr-only">{caption}</caption>}
      <thead>
        <tr className="border-b border-border text-xs uppercase tracking-wide text-muted">
          {head.map((h, i) => (
            <th key={i} scope="col" className="py-2 pr-4 font-medium">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i} className="border-b border-border last:border-0">
            {r.map((c, j) => (
              <td key={j} className="py-2 pr-4 align-top tabular-nums">
                {c}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
    </div>
  );
}

export function Legend({ items }: { items: { label: string; color: string }[] }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted" aria-hidden="true">
      {items.map((i) => (
        <li key={i.label} className="flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: i.color }} />
          {i.label}
        </li>
      ))}
    </ul>
  );
}
