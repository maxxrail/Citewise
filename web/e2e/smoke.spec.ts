import { expect, test } from "@playwright/test";

/** Module 8 acceptance: demo login -> overview -> prompt drill-down -> approve a draft. */
test("demo login, overview, prompt drill-down, approve a content draft", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/login/);
  await page.getByRole("button", { name: /enter the demo|sign in/i }).click();

  // Overview with real numbers, not an empty state.
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  await expect(page.getByText("Visibility Score").first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Trend over scans" })).toBeVisible();
  await expect(page.getByText("No extracted scans")).toHaveCount(0);

  // Prompts -> one prompt -> every engine's answer.
  const nav = page.getByRole("navigation", { name: "Main" });
  await nav.getByRole("link", { name: "Prompts & topics", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Prompts & topics" })).toBeVisible();
  const promptTable = page.locator("table", { has: page.locator("caption", { hasText: "Brand mentions per prompt" }) });
  await promptTable.locator("tbody tr a").first().click();
  await expect(page.getByText(/Each engine's answer in scan/)).toBeVisible();
  for (const engine of ["ChatGPT", "Claude", "Gemini", "Perplexity"]) {
    await expect(page.getByRole("heading", { level: 2, name: new RegExp(engine) })).toBeVisible();
  }
  await expect(page.getByText(/Sources cited/).first()).toBeVisible();

  // Content -> a draft in the queue -> approve.
  await nav.getByRole("link", { name: "Content", exact: true }).click();
  const queued = page.locator("li", { has: page.getByText("awaiting approval") }).first();
  await queued.getByRole("link").click();
  await expect(page.getByRole("heading", { name: "Rubric scores" })).toBeVisible();
  const approve = page.getByRole("button", { name: "Approve" });
  await expect(approve).toBeEnabled();
  await approve.click();
  // The action re-renders the page: the item is now approved, the review form is gone
  // and the approval is in the review history.
  await expect(page.getByRole("heading", { name: "Review history" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Approve" })).toHaveCount(0);
  await expect(page.locator("header").getByText("approved", { exact: true })).toBeVisible();
});

test("every dashboard page renders without an error state", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("button", { name: /enter the demo|sign in/i }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  const base = page.url().replace(/\/$/, "");
  for (const [path, heading] of [
    ["/prompts", "Prompts & topics"],
    ["/competitors", "Competitors"],
    ["/citations", "Citations"],
    ["/factcheck", "FactCheck"],
    ["/content", "Content"],
    ["/crawlers", "Crawlers"],
    ["/ops", "Ops & evals"],
  ]) {
    await page.goto(base + path);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    await expect(page.locator("main [role=alert]")).toHaveCount(0); // not the dev route announcer
    if (process.env.SCREENSHOTS) await page.screenshot({ path: `${process.env.SCREENSHOTS}/${heading.replace(/\W+/g, "-")}.png`, fullPage: true });
  }
});
