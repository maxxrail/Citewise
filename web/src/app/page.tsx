import { redirect } from "next/navigation";

import { EmptyState } from "@/components/ui";
import { brandsWithData } from "@/lib/api";

export const dynamic = "force-dynamic";

/** "/" opens the first brand that has scans. */
export default async function Home() {
  const brands = await brandsWithData();
  if (brands.length) redirect(`/b/${brands[0].brand.id}`);
  return (
    <main className="mx-auto max-w-xl p-10">
      <EmptyState
        title="No brands yet"
        hint="Start the API and seed the demo workspace: docker compose exec api citewise demo seed"
      />
    </main>
  );
}
