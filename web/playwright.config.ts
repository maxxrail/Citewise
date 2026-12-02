import { defineConfig, devices } from "@playwright/test";

/** Smoke test against a running stack (docker compose up, or `npm run dev` + the API).
 * BASE_URL defaults to the compose port. The test approves a content item, so run it on
 * a demo workspace you don't mind changing (not the read-only public demo). */
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
