import { notFound } from "next/navigation";

import { Sidebar } from "@/components/nav";
import { brandsWithData } from "@/lib/api";

import { logout } from "../../login/actions";

export default async function BrandLayout({ children, params }: LayoutProps<"/b/[brandId]">) {
  const { brandId } = await params;
  const id = Number(brandId);
  const brands = await brandsWithData();
  if (brands.length && !brands.some((b) => b.brand.id === id)) notFound();
  return (
    <div className="mx-auto flex min-h-screen max-w-7xl flex-col gap-6 px-4 py-6 md:flex-row md:gap-8 md:px-8">
      <a href="#main" className="sr-only focus:not-sr-only">
        Skip to content
      </a>
      <aside className="shrink-0 md:w-52">
        <div className="md:sticky md:top-6">
          <Sidebar brandId={id} brands={brands.map((b) => ({ id: b.brand.id, name: b.brand.name, runs: b.runs }))} />
          <form action={logout} className="mt-8">
            <button type="submit" className="text-xs text-muted underline-offset-2 hover:underline">
              Sign out
            </button>
          </form>
        </div>
      </aside>
      <main id="main" className="min-w-0 flex-1">
        {children}
      </main>
    </div>
  );
}
