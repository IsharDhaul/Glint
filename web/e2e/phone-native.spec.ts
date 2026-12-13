import { expect, test, type Locator, type Page } from "@playwright/test";

// Phones feel like an app (WT-74): the viewport and status bar, the tab bar and its More sheet,
// sheets you pull down to close, the drawer you push away, 16px fields, no shortcut hints on a
// touch screen, and bars that sit above the tab bar. Emulated touch at 390 × 844: the real-phone
// checks (the keyboard, safe areas, the feel of a fling) are in docs/decisions/WT-74.md.
test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

const tabs = (page: Page) => page.getByRole("navigation", { name: "Tabs" });

/** Drag `el` by (dx, dy) as a finger would, `steps` moves `ms` apart, then lift. */
async function fling(page: Page, el: Locator, dx: number, dy: number, opts: { steps?: number; ms?: number; touch?: boolean } = {}) {
  const { steps = 8, ms = 16, touch = false } = opts;
  const box = (await el.boundingBox())!;
  const x = box.x + box.width / 2;
  const y = box.y + Math.min(box.height / 2, 20);
  const fire = (type: string, i: number) =>
    el.dispatchEvent(type, { pointerId: 7, pointerType: touch ? "touch" : "mouse", isPrimary: true, button: 0, buttons: type === "pointerup" ? 0 : 1, clientX: x + (dx * i) / steps, clientY: y + (dy * i) / steps });
  await fire("pointerdown", 0);
  for (let i = 1; i <= steps; i++) {
    await page.waitForTimeout(ms);
    await fire("pointermove", i);
  }
  await fire("pointerup", steps);
}

test("the viewport runs under the notch, never stops zoom, and the status bar takes the theme's ground", async ({ page }) => {
  await page.goto("/library?mock=ok");
  const viewport = await page.locator('meta[name="viewport"]').getAttribute("content");
  expect(viewport).toContain("viewport-fit=cover");
  expect(viewport).toContain("interactive-widget=resizes-content");
  expect(viewport).not.toMatch(/maximum-scale|user-scalable/);
  await expect(page.locator('meta[name="theme-color"]')).toHaveAttribute("content", "#110E0B");
  await page.evaluate(() => localStorage.setItem("glint.theme", "assay"));
  await page.reload();
  await expect(page.locator('meta[name="theme-color"]')).toHaveAttribute("content", "#E8DCC4");
  await page.evaluate(() => localStorage.removeItem("glint.theme"));
});

test("the tab bar: four places and More, the current one marked; the top bar keeps only the wordmark and search", async ({ page }) => {
  await page.goto("/screener?mock=ok");
  await expect(tabs(page).getByRole("link")).toHaveText(["Home", "Screener", "Nebula", "Fund"]);
  await expect(tabs(page).getByRole("link", { name: "Screener" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("banner").getByRole("button", { name: "Settings" })).toBeHidden();
  await tabs(page).getByRole("link", { name: "Fund" }).tap();
  await expect(page).toHaveURL(/\/fund/);
  await expect(tabs(page).getByRole("link", { name: "Fund" })).toHaveAttribute("aria-current", "page");
});

test("More lists the other pages and Settings; Esc closes it and focus goes back", async ({ page }) => {
  await page.goto("/library?mock=ok");
  const more = tabs(page).getByRole("button", { name: "More" });
  await expect(more).toHaveAttribute("aria-current", "page");
  await more.tap();
  const sheet = page.getByRole("dialog", { name: "More" });
  await expect(sheet.getByRole("link")).toHaveText(["Pitches", "Library", "Settings"]);
  await expect(sheet.getByRole("button", { name: "Research" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(sheet).toHaveCount(0);
  await expect(more).toBeFocused();
});

test("a sheet pulled down a little settles back; flung down, it closes", async ({ page }) => {
  await page.goto("/library?mock=ok");
  await tabs(page).getByRole("button", { name: "More" }).tap();
  const sheet = page.getByRole("dialog", { name: "More" });
  await expect(sheet).toBeVisible();
  const title = sheet.getByRole("heading", { name: "More" });
  // Where it rests once it has risen.
  let top = -1;
  await expect.poll(async () => {
    const y = (await sheet.boundingBox())!.y;
    const still = Math.abs(y - top) < 0.5;
    top = y;
    return still;
  }).toBe(true);
  // A short slow pull: back where it was.
  await fling(page, title, 0, 40, { steps: 10, ms: 40 });
  await expect.poll(async () => Math.abs((await sheet.boundingBox())!.y - top)).toBeLessThanOrEqual(2);
  // A quick flick: gone.
  await fling(page, title, 0, 120, { steps: 4, ms: 12 });
  await expect(sheet).toHaveCount(0);
});

test("the filters sheet closes when flung down by its header", async ({ page }) => {
  await page.goto("/screener?mock=ok");
  await page.getByRole("button", { name: /^Filters/ }).tap();
  const sheet = page.getByRole("dialog", { name: "Edit the screen" });
  await expect(sheet).toBeVisible();
  await fling(page, sheet.getByRole("heading", { name: "Edit the screen" }), 0, 200, { steps: 4, ms: 12 });
  await expect(sheet).toHaveCount(0);
});

test("the company drawer closes when its header is pushed to the right with a finger", async ({ page }) => {
  await page.goto("/screener?mock=ok");
  await page.waitForLoadState("networkidle");
  await page.locator("tbody tr[data-index]").first().tap();
  const drawer = page.getByRole("dialog");
  await expect(drawer).toBeVisible();
  await fling(page, drawer.getByRole("heading", { level: 2 }), 220, 0, { steps: 4, ms: 12, touch: true });
  await expect(drawer).toBeHidden();
});

test("the tab bar steps aside while a field has the keyboard, and fields are 16px so iOS doesn't zoom", async ({ page }) => {
  await page.goto("/metrics?mock=ok");
  const search = page.getByRole("searchbox", { name: "Search metrics" }).or(page.getByRole("textbox", { name: "Search metrics" }));
  expect(Number.parseFloat(await search.evaluate((el) => getComputedStyle(el).fontSize))).toBeGreaterThanOrEqual(16);
  await expect(tabs(page)).toBeVisible();
  await search.tap();
  await expect(tabs(page)).toBeHidden();
  await search.blur();
  await expect(tabs(page)).toBeVisible();
});

test("the company page's next steps: one row above the tab bar, short labels, no shortcut keys", async ({ page }) => {
  await page.goto("/screener?mock=ok");
  const ticker = (await page.locator("tbody tr[data-index]").first().getByRole("rowheader").innerText()).trim().split(/\s/)[0]!;
  await page.goto(`/screener/${ticker}?mock=ok`);
  const steps = page.getByRole("navigation", { name: "Next steps" });
  await expect(steps.getByRole("link", { name: "Research report" })).toBeVisible();
  expect(await steps.locator("kbd").count()).toBeGreaterThan(0);
  for (const k of await steps.locator("kbd").all()) await expect(k).toBeHidden();
  const bar = (await steps.boundingBox())!;
  const tabBar = (await tabs(page).boundingBox())!;
  expect(Math.abs(bar.y + bar.height - tabBar.y)).toBeLessThanOrEqual(1);
  // One row: every step at the same height.
  const ys = await steps.locator("a, button").evaluateAll((els) => [...new Set(els.map((e) => Math.round(e.getBoundingClientRect().top)))]);
  expect(ys).toHaveLength(1);
});

test("the as-of line is one line with both dates, and opens to the build", async ({ page }) => {
  await page.goto("/library?mock=ok");
  const summary = page.locator("summary", { hasText: /^Filings \d{4}-\d{2}-\d{2} · Prices \d{4}-\d{2}-\d{2} close/ });
  await expect(summary).toBeVisible();
  expect((await summary.boundingBox())!.height).toBeLessThanOrEqual(30);
  const full = /^Filings as of .* ET\. Prices at the close of/;
  // The full line is on the page once, for wide screens, and hidden here; it opens under the summary.
  await expect(page.getByText(full)).toBeHidden();
  await summary.tap();
  await expect(page.getByRole("group").getByText(full)).toBeVisible();
});

test("tablets keep the top bar's Menu and have no tab bar", async ({ page }) => {
  await page.setViewportSize({ width: 1024, height: 800 });
  await page.goto("/library?mock=ok");
  await expect(tabs(page)).toBeHidden();
  await expect(page.getByRole("button", { name: "Menu" })).toBeVisible();
});
