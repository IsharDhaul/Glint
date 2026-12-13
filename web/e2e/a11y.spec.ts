import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

// Automated WCAG 2.1 A/AA checks (axe) on every page and the main overlays, in both themes
// (Night, the default, and Assay) at 1440 and 390 wide. Fails on serious and critical
// violations; minor/moderate are printed for review.

const THEMES = ["night", "assay"] as const;
// The call reader is listed only while NEXT_PUBLIC_GLINT_CALLS=1 (WT-61).
const CALLS = process.env.NEXT_PUBLIC_GLINT_CALLS === "1";
// Every route in the app.
const PAGES = ["/", "/presets", "/metrics", "/about", "/screener/SYN0001", "/research/SYN0001", "/research/SYN0001/filing", "/research/AAPL/filing", "/dev/kitchen-sink", "/saved", ...(CALLS ? ["/calls", "/calls/fict-03-2026q3"] : []), "/pitches", "/pitches/mock-pitch-long", "/pitches/mock-pitch-short", "/fund", "/fund/room", "/fund/room/00000000000000000000000000000062", "/library", "/lab", "/settings"];

async function scan(page: Page, label: string) {
  // Contrast is judged at rest: an entrance still fading in (Home's hero, 0.7 s) reads as faint
  // text to axe on a slow machine. Wait for every finite animation running now, at most 3 s.
  await page.evaluate(() =>
    Promise.race([
      Promise.all(
        document
          .getAnimations()
          .filter((a) => a.effect?.getComputedTiming().iterations !== Infinity)
          .map((a) => a.finished.catch(() => undefined)),
      ),
      new Promise((resolve) => setTimeout(resolve, 3000)),
    ]),
  );
  const res = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const bad = res.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  const summary = bad.map((v) => `${v.id} (${v.impact}): ${v.help}\n  ${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join("\n  ")}`);
  expect(summary, `${label}\n${summary.join("\n")}`).toEqual([]);
}

for (const theme of THEMES) {
  test.describe(`${theme} theme`, () => {
    test.beforeEach(async ({ page }) => {
      await page.addInitScript((t) => localStorage.setItem("glint.theme", t), theme);
    });

    test.describe("desktop (1440 wide)", () => {
      test.use({ viewport: { width: 1440, height: 900 } });

      test("screener with a preset, drawer and picker", async ({ page }) => {
        test.setTimeout(90_000); // three full axe scans of a dense page
        await page.goto("/screener?mock=ok");
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        await page.getByRole("button", { name: "Presets" }).click();
        await page.getByRole("menuitem", { name: /Quality compounders/ }).click();
        await expect(page.getByRole("list", { name: /Sieve/ })).toContainText("ROIC ≥ 15.0%");
        await page.getByRole("button", { name: "Expand ROIC" }).click();
        await expect(page.getByRole("figure", { name: /ROIC distribution/ })).toBeVisible();
        await scan(page, `${theme} screener`);

        await page.locator("tbody tr[data-index]").first().click();
        await expect(page.getByRole("dialog").getByRole("region", { name: "History" })).toBeVisible();
        await scan(page, `${theme} drawer`);
        await page.keyboard.press("Escape");

        await page.getByRole("button", { name: "Add filter" }).click();
        await expect(page.getByRole("dialog", { name: "Add a filter" })).toBeVisible();
        await scan(page, `${theme} metric picker`);
      });

      test("overlays: universe panel, compare sheet, command palette", async ({ page }) => {
        test.setTimeout(90_000);
        await page.goto("/screener?mock=ok");
        await page.getByRole("button", { name: "Presets" }).click();
        await page.getByRole("menuitem", { name: /Quality compounders/ }).click();
        await expect(page.getByRole("list", { name: /Sieve/ })).toContainText("ROIC ≥ 15.0%");
        await page.getByRole("button", { name: /^Universe \d+ rules/ }).click();
        await expect(page.locator("#universe-chips")).toBeVisible();
        await scan(page, `${theme} universe panel`);
        await page.keyboard.press("Escape");

        const rows = page.locator("tbody tr[data-index]");
        for (const i of [0, 1]) {
          await rows.nth(i).focus();
          await page.keyboard.press("x");
        }
        await page.getByRole("region", { name: "Compare tray" }).getByRole("button", { name: "Compare 2" }).click();
        await expect(page.getByRole("dialog", { name: "Compare 2 companies" })).toBeVisible();
        await scan(page, `${theme} compare sheet`);
        await page.keyboard.press("Escape");

        await page.keyboard.press("ControlOrMeta+k");
        await expect(page.getByRole("dialog", { name: "Search and commands" })).toBeVisible();
        await scan(page, `${theme} command palette`);
      });

      test("kit overlays: a click popover and a ticker preview open", async ({ page }) => {
        await page.goto("/dev/kitchen-sink?mock=ok");
        await page.locator('[data-kit-column="assay"]').getByRole("button", { name: "Click popover" }).click();
        await expect(page.getByRole("dialog", { name: "Sample popover" })).toBeVisible();
        await scan(page, `${theme} click popover`);
        await page.keyboard.press("Escape");
        await page.locator('[data-kit-column="night"]').getByRole("link", { name: "SYN0001" }).focus();
        await expect(page.getByRole("tooltip")).toContainText("Market cap");
        await scan(page, `${theme} ticker preview`);
      });

      for (const path of PAGES) {
        test(`page ${path}`, async ({ page }) => {
          await page.goto(`${path}?mock=ok`);
          await page.waitForLoadState("networkidle");
          await scan(page, `${theme} ${path}`);
        });
      }
    });

    test.describe("phone (390 wide)", () => {
      test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

      test("screener and the filters sheet", async ({ page }) => {
        test.setTimeout(60_000);
        await page.goto("/screener?mock=ok");
        await page.getByRole("button", { name: "Presets" }).click();
        await page.getByRole("menuitem", { name: /Quality compounders/ }).click();
        await expect(page.getByRole("button", { name: "Filters (5)" })).toBeVisible();
        await scan(page, `${theme} phone screener`);
        await page.getByRole("button", { name: "Filters (5)" }).click();
        await expect(page.getByRole("dialog", { name: "Edit the screen" })).toBeVisible();
        await scan(page, `${theme} phone filters sheet`);
      });

      test("the tab bar's More sheet", async ({ page }) => {
        await page.goto("/presets?mock=ok");
        await page.getByRole("navigation", { name: "Tabs" }).getByRole("button", { name: "More" }).click();
        await expect(page.getByRole("dialog", { name: "More" }).getByRole("link", { name: "Library" })).toBeVisible();
        await scan(page, `${theme} phone more`);
      });

      for (const path of PAGES) {
        test(`phone page ${path}`, async ({ page }) => {
          await page.goto(`${path}?mock=ok`);
          await page.waitForLoadState("networkidle");
          await scan(page, `${theme} phone ${path}`);
        });
      }
    });
  });
}
