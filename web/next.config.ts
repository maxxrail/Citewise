import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Every page is per-request data from the API (no-store fetches): nothing to prerender,
  // so Cache Components (a scaffold default in Next 16) is off and pages render
  // dynamically with route-level loading.tsx boundaries. See docs/DECISIONS.md, Module 8.
  cacheComponents: false,
  // A small self-contained server for the Docker image (node server.js, no node_modules).
  output: "standalone",
  poweredByHeader: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
