import "server-only";

import type { components } from "./api-types";

/** The API base URL, server side only (the browser never talks to the API directly:
 * every page is a Server Component and every write is a Server Action). */
export const API_URL = process.env.API_URL ?? "http://localhost:8000";

export type Brand = components["schemas"]["BrandRead"];
export type Topic = components["schemas"]["TopicRead"];

export type ApiResult<T> =
  | { ok: true; data: T }
  | { ok: false; status: number; message: string };

/** GET a JSON endpoint. Never throws: pages render an empty or error state instead. */
export async function api<T>(path: string): Promise<ApiResult<T>> {
  try {
    const res = await fetch(`${API_URL}${path}`, { cache: "no-store" });
    if (!res.ok) {
      let message = res.statusText;
      try {
        const body = await res.json();
        message = typeof body.detail === "string" ? body.detail : message;
      } catch {
        /* not JSON */
      }
      return { ok: false, status: res.status, message };
    }
    return { ok: true, data: (await res.json()) as T };
  } catch {
    return { ok: false, status: 0, message: `Can't reach the API at ${API_URL}.` };
  }
}

export async function apiPost<T>(path: string, body: unknown): Promise<ApiResult<T>> {
  try {
    const res = await fetch(`${API_URL}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const detail = typeof data.detail === "string" ? data.detail : res.statusText;
      return { ok: false, status: res.status, message: detail };
    }
    return { ok: true, data: data as T };
  } catch {
    return { ok: false, status: 0, message: `Can't reach the API at ${API_URL}.` };
  }
}

/** Brands with at least one scan come first, so "/" lands on a populated dashboard. */
export async function brandsWithData(): Promise<{ brand: Brand; runs: number }[]> {
  const brands = await api<Brand[]>("/brands");
  if (!brands.ok) return [];
  const withRuns = await Promise.all(
    brands.data.map(async (brand) => {
      const tl = await api<unknown[]>(`/brands/${brand.id}/timeline`);
      return { brand, runs: tl.ok ? tl.data.length : 0 };
    }),
  );
  return withRuns.sort((a, b) => Number(b.runs > 0) - Number(a.runs > 0) || a.brand.id - b.brand.id);
}
