export const pct = (v: number | null | undefined, digits = 0) =>
  v == null || Number.isNaN(v) ? "–" : `${(v * 100).toFixed(digits)}%`;

export const num = (v: number | null | undefined, digits = 1) =>
  v == null || Number.isNaN(v) ? "–" : v.toFixed(digits);

export const int = (v: number | null | undefined) =>
  v == null ? "–" : Math.round(v).toLocaleString("en-US");

export const usd = (v: number | null | undefined) =>
  v == null ? "–" : v < 0.01 && v > 0 ? `$${v.toFixed(4)}` : `$${v.toFixed(2)}`;

/** Engine-cited URLs are untrusted: link only http(s), anything else renders as text. */
export function safeHref(url: string | null | undefined): string | undefined {
  if (!url) return undefined;
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:" ? u.toString() : undefined;
  } catch {
    return undefined;
  }
}

export const day = (iso: string) =>
  new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });

/** Fixed categorical order (dataviz reference palette, light mode): color follows the
 * entity, never its rank, so each engine keeps its color on every page. */
export const ENGINES = ["openai", "anthropic", "gemini", "perplexity"] as const;
export const ENGINE_LABEL: Record<string, string> = {
  openai: "ChatGPT",
  anthropic: "Claude",
  gemini: "Gemini",
  perplexity: "Perplexity",
};
export const SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
export const ENGINE_COLOR: Record<string, string> = Object.fromEntries(ENGINES.map((e, i) => [e, SERIES[i]]));
export const CATEGORY_COLOR: Record<string, string> = {
  training: SERIES[0],
  search: SERIES[1],
  user: SERIES[2],
  other: SERIES[3],
};
/** Reserved status colors: never used for a series, always paired with a label. */
export const STATUS = { good: "#0aac23", critical: "#dc3c3d", neutral: "#9a9a9a" };
