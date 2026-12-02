// Records the README walkthrough (about 30 s) as a WebM with Playwright, from a running
// stack (default http://localhost:3000). Convert to GIF with scripts/make_gif.py.
//   cd web; node ../scripts/record_demo.mjs http://localhost:3000 ../docs/media
import { chromium } from "@playwright/test";

const base = process.argv[2] ?? "http://localhost:3000";
const outDir = process.argv[3] ?? "../docs/media";
const browser = await chromium.launch();
const context = await browser.newContext({
  viewport: { width: 1280, height: 800 },
  recordVideo: { dir: outDir, size: { width: 1280, height: 800 } },
});
const page = await context.newPage();
const pause = (ms) => page.waitForTimeout(ms);
const nav = page.getByRole("navigation", { name: "Main" });

await page.goto(`${base}/login`);
await pause(1200);
await page.getByRole("button", { name: /enter the demo/i }).click();
await page.getByRole("heading", { name: "Trend over scans" }).waitFor();
await pause(3500);

await nav.getByRole("link", { name: "Prompts & topics", exact: true }).click();
await page.getByRole("heading", { level: 1, name: "Prompts & topics" }).waitFor();
await pause(2500);
await page.locator("table").nth(1).locator("tbody tr a").first().click();
await page.getByText("Sources cited").first().waitFor();
await pause(3000);
await page.mouse.wheel(0, 500);
await pause(2000);

await nav.getByRole("link", { name: "Competitors", exact: true }).click();
await page.getByRole("heading", { name: "Share of voice" }).waitFor();
await pause(2500);

await nav.getByRole("link", { name: "FactCheck", exact: true }).click();
await page.getByRole("heading", { level: 1, name: "FactCheck" }).waitFor();
await pause(1500);
await page.mouse.wheel(0, 600);
await pause(2000);

await nav.getByRole("link", { name: "Content", exact: true }).click();
await page.getByRole("heading", { level: 1, name: "Content" }).waitFor();
await pause(1500);
await page.locator("main ul a").first().click();
await page.getByRole("heading", { name: "Rubric scores" }).waitFor();
await pause(3000);

await nav.getByRole("link", { name: "Crawlers", exact: true }).click();
await page.getByRole("heading", { name: "Verified vs spoofed" }).waitFor();
await pause(3000);

await nav.getByRole("link", { name: "Ops & evals", exact: true }).click();
await page.getByRole("heading", { name: "Latest eval scores" }).waitFor();
await pause(1000);
await page.mouse.wheel(0, 700);
await pause(2500);

const video = page.video();
await context.close();
await browser.close();
console.log(video ? await video.path() : "no video");
