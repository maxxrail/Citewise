"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

const PAGES = [
  { href: "", label: "Overview" },
  { href: "/prompts", label: "Prompts & topics" },
  { href: "/competitors", label: "Competitors" },
  { href: "/citations", label: "Citations" },
  { href: "/factcheck", label: "FactCheck" },
  { href: "/content", label: "Content" },
  { href: "/crawlers", label: "Crawlers" },
  { href: "/ops", label: "Ops & evals" },
];

export function Sidebar({ brandId, brands }: { brandId: number; brands: { id: number; name: string; runs: number }[] }) {
  const pathname = usePathname();
  const router = useRouter();
  const base = `/b/${brandId}`;
  const sub = pathname.slice(base.length);
  return (
    <nav aria-label="Main" className="flex flex-col gap-6">
      <div>
        <Link href="/" className="text-sm font-semibold tracking-wide text-accent">
          CITEWISE
        </Link>
        <label htmlFor="brand" className="mt-4 block text-xs font-medium uppercase tracking-wide text-muted">
          Brand
        </label>
        {/* Changes only on "Go": navigating on change would fire while a keyboard user
            arrows through the options (WCAG 3.2.2, On Input). */}
        <form
          className="mt-1 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            // Same section for the other brand; a drill-down (/prompts/123) goes to its list.
            const id = new FormData(e.currentTarget).get("brand");
            const section = sub.split("/")[1];
            router.push(`/b/${id}${section ? `/${section}` : ""}`);
          }}
        >
          <select
            id="brand"
            name="brand"
            defaultValue={brandId}
            key={brandId}
            className="w-full rounded-md border border-border bg-surface px-2 py-1.5 text-sm"
          >
          {brands.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name}
              {b.runs ? "" : " (no scans)"}
            </option>
          ))}
          </select>
          <button type="submit" className="rounded-md border border-border bg-surface px-3 text-sm hover:bg-[#f1f1f1]">
            Go
          </button>
        </form>
      </div>
      <ul className="flex flex-row flex-wrap gap-0.5 md:flex-col">
        {PAGES.map((p) => {
          const href = base + p.href;
          const active = p.href ? sub.startsWith(p.href) : sub === "" || sub === "/";
          return (
            <li key={p.label}>
              <Link
                href={href}
                aria-current={active ? "page" : undefined}
                className={`block rounded-md px-3 py-1.5 text-sm ${
                  active ? "bg-accent-soft font-medium text-accent" : "text-foreground hover:bg-[#f1f1f1]"
                }`}
              >
                {p.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
