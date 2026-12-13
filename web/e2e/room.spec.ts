import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

// The agent room as a session (WT-60, DUNE.md D9): debates on the left, one transcript with tool
// rows and the mandate checks in the flow, the plan beside it, and your decision docked at the
// bottom. The mock holds the engine's recorded debates (the synthetic suite's and the first live
// one, ADBE) and two cut from the suite debate: one withheld, one running that drops (mocks/room.ts).

const SUITE = "00000000000000000000000000000062";
const LIVE = "0000000000000000000000003b9aca05";
const WITHHELD = "00000000000000000000000000000063";
const RUNNING = "00000000000000000000000000000064";

const steps = (page: Page) => page.getByRole("list", { name: "The debate, in order" }).locator("> li");
const planState = (page: Page, key: string) => page.locator(`[data-plan="${key}"]`);

async function axe(page: Page, label: string) {
  const res = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const bad = res.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(bad.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`), label).toEqual([]);
}

test.describe("desktop", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("the room lists every debate by day and says how to start one", async ({ page }) => {
    await page.goto("/fund/room?mock=ok");
    await expect(page.getByRole("heading", { level: 1, name: "Agent room" })).toBeVisible();
    await expect(page.getByRole("main")).not.toContainText("Paper money only");
    const nav = page.getByRole("navigation", { name: "Debates" });
    await expect(nav.locator("[data-debate]")).toHaveCount(8); // with WT-69's four recorded debates
    await expect(nav.locator(`[data-debate="${LIVE}"]`)).toContainText("Waiting for you");
    await expect(nav.locator(`[data-debate="${WITHHELD}"]`)).toContainText("Withheld");
    const start = page.getByRole("form", { name: "Start a debate" });
    await start.getByLabel("Ticker").fill("adbe");
    await expect(start.getByRole("button", { name: "Start the debate" })).toBeDisabled();
    await expect(page.getByRole("main")).toContainText("Model spend this month $0.11 of $50.00");
    await expect(page.getByRole("main").getByRole("note")).toContainText("Mock mode replays one recorded debate and can't run a new one.");
    await nav.locator(`[data-debate="${LIVE}"]`).click();
    await expect(page).toHaveURL(new RegExp(`/fund/room/${LIVE}`));
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Should the fund buy ADBE?");
  });

  test("the transcript: turns and both mandate checks in order, Nebula's name, no model id", async ({ page }) => {
    await page.goto(`/fund/room/${LIVE}?mock=ok`);
    await expect(steps(page)).toHaveCount(6);
    await expect(steps(page).nth(0).getByRole("heading")).toHaveText("Proposes 7.0% of the fund");
    await expect(steps(page).nth(1)).toContainText("Mandate check on the proposal: every limit passes.");
    await expect(steps(page).nth(2).getByRole("heading")).toHaveText("Accepts up to 5.0%");
    await expect(steps(page).nth(3).getByRole("heading")).toHaveText("Revises to 5.0% of the fund");
    await expect(steps(page).nth(4)).toContainText("Mandate check on the revised proposal");
    await expect(steps(page).nth(5).getByRole("heading")).toHaveText("Approves at 5.0%");
    const main = page.getByRole("main");
    await expect(main).toContainText("Proposed from research report a80fa8f5");
    await expect(page.locator("[data-turn]").first()).toContainText("Nebula");
    await expect(main).not.toContainText(/claude-|Paper money only|stop_loss|lag_spy|take_profit/);
    // Prose is set in the body face, not the display face (WT-57).
    const face = await page.locator("[data-turn] p.text-report").first().evaluate((el) => getComputedStyle(el).fontFamily);
    expect(face).not.toMatch(/Schibsted/);
    // The plan: every step done, your decision current, the decision-time check to come.
    await expect(planState(page, "revise")).toHaveAttribute("data-state", "done");
    await expect(planState(page, "decide")).toHaveAttribute("data-state", "current");
    await expect(planState(page, "check-decision")).toHaveAttribute("data-state", "pending");
    await expect(page.getByRole("region", { name: "Mandate after this trade" })).toContainText("ADBE would be 5.0% against a 15% limit.");
    await expect(page.getByRole("region", { name: "Sources" }).getByRole("link", { name: "0000796343-26-000156" })).toHaveAttribute("href", /sec\.gov\/Archives\/edgar\/data\/796343\/000079634326000156/);
  });

  test("every figure in a turn opens down to its accession", async ({ page }) => {
    await page.goto(`/fund/room/${LIVE}?mock=ok`);
    const first = page.locator("[data-turn]").first();
    const read = first.getByRole("button", { name: "Read research report a80fa8f5 · 13 claims cited" });
    await expect(read).toHaveAttribute("aria-expanded", "false");
    await read.click();
    await expect(read).toHaveAttribute("aria-expanded", "true");
    const roic = first.locator('[data-claim="metric.roic"]').first();
    await expect(roic).toContainText("63.5%");
    await expect(roic.getByRole("link", { name: "0000796343-26-000156" })).toHaveAttribute("href", /sec\.gov\/Archives\/edgar/);
    // A price is a price, labelled tier 2, not a filing.
    await expect(first.locator('[data-claim="metric.return_12m"]').first()).toContainText("a market price (tier 2)");
    // The risk manager cites no keys; its figures are found in its text, every one in the report.
    const risk = page.locator('[data-turn="risk"]');
    await risk.getByRole("button", { name: /^Figures in its text · 14 of 14 found in the report$/ }).click();
    await expect(risk.locator("[data-claim]")).toHaveCount(14);
    for (const turn of await page.locator("[data-turn]").all()) await expect(turn.getByRole("button", { name: "Grounded · every figure in its text traced" })).toBeVisible();
    // A check opens to the engine's own sentences.
    await steps(page).nth(1).getByRole("button", { name: /The 8 limits/ }).click();
    await expect(steps(page).nth(1)).toContainText("ADBE would be 7.0% against a 15% limit.");
  });

  test("the recorded debate replays end to end, then you approve and the receipt joins", async ({ page }) => {
    await page.goto(`/fund/room/${LIVE}?mock=ok`);
    const replay = page.getByRole("group", { name: "Replay" });
    await replay.getByRole("radio", { name: "2x" }).click();
    await replay.getByRole("button", { name: "Replay" }).click();
    await expect(page.getByRole("main").locator('[data-provenance="illustrative"]').first()).toContainText("replay of a recorded debate");
    await expect(steps(page)).toHaveCount(0);
    await expect(page.getByRole("region", { name: "Your decision" })).toHaveCount(0);
    await expect(steps(page)).toHaveCount(1);
    await expect(page.getByRole("status").filter({ hasText: "reading" })).toBeVisible();
    await expect(planState(page, "propose")).toHaveAttribute("data-state", "done");
    await replay.getByRole("button", { name: "Pause" }).click();
    const at = await steps(page).count();
    await replay.getByRole("button", { name: "Skip to the next" }).click();
    await expect(steps(page)).toHaveCount(at + 1);
    await replay.getByRole("button", { name: "Resume" }).click();
    // Every turn and both checks, then the decision bar.
    await expect(steps(page)).toHaveCount(6, { timeout: 10_000 });
    const dock = page.getByRole("region", { name: "Your decision" });
    await expect(dock).toBeVisible({ timeout: 10_000 });
    await expect(dock.getByRole("button", { name: "Approve 5.0%" })).toBeVisible();
    await dock.getByRole("button", { name: "Approve 5.0%" }).click();
    // The final limit check at decision time is its own row (principle 11), then the receipt.
    await expect(page.locator('[data-check="decision"]')).toContainText("Limit check at decision time on the decision: every limit passes.");
    const receipt = page.getByRole("region", { name: "The decision" });
    await expect(receipt).toContainText("Approved 5.0%. Fills at the next close.");
    await expect(receipt.getByRole("link", { name: "see the ledger" })).toHaveAttribute("href", "/fund");
    await expect(dock).toHaveCount(0);
    await expect(planState(page, "check-decision")).toHaveAttribute("data-state", "done");
  });

  test("approve at a smaller size with a reason, by keyboard alone; focus returns to the transcript", async ({ page }) => {
    await page.goto(`/fund/room/${SUITE}?mock=ok`);
    const dock = page.getByRole("region", { name: "Your decision" });
    await expect(dock).toContainText("Up to 3.0%, the checked size. The portfolio manager chose 3.0%.");
    const slider = dock.getByRole("slider", { name: "Size, as a share of the fund" });
    await slider.focus();
    for (let i = 0; i < 4; i++) await page.keyboard.press("ArrowLeft");
    await expect(slider).toHaveAttribute("aria-valuetext", "2.0%");
    for (let i = 0; i < 12; i++) await page.keyboard.press("ArrowRight");
    await expect(slider).toHaveAttribute("aria-valuetext", "3.0%"); // never past the checked size
    for (let i = 0; i < 4; i++) await page.keyboard.press("ArrowLeft");
    await page.keyboard.press("Tab");
    await page.keyboard.type("Smaller until the 10-K lands");
    await page.keyboard.press("Escape"); // leaves the field: the keys belong to the page again
    await expect(page.locator("[data-step]").last()).toBeFocused();
    await page.keyboard.press("a");
    const receipt = page.getByRole("region", { name: "The decision" });
    await expect(receipt).toContainText("Approved 2.0%. Fills at the next close.");
    await expect(receipt).toContainText("Reason: Smaller until the 10-K lands");
    await expect(receipt).toContainText("Sell if it falls 20.0% from cost");
    await expect(receipt).toBeFocused();
    await expect(page.locator('[data-check="decision"]')).toContainText("SYN0001 would be 2.0%");
  });

  test("reject by keyboard asks first, orders nothing and skips the decision-time check", async ({ page }) => {
    await page.goto(`/fund/room/${LIVE}?mock=ok`);
    await expect(page.getByRole("region", { name: "Your decision" })).toBeVisible();
    await page.keyboard.press("r");
    const dialog = page.getByRole("dialog", { name: "Reject this trade?" });
    await expect(dialog).toBeVisible();
    await page.keyboard.press("Escape"); // keep it open
    await expect(dialog).toHaveCount(0);
    await expect(page.getByRole("region", { name: "The decision" })).toHaveCount(0);
    await page.keyboard.press("r");
    await dialog.getByRole("button", { name: "Reject" }).focus();
    await page.keyboard.press("Enter");
    const receipt = page.getByRole("region", { name: "The decision" });
    await expect(receipt).toContainText("Rejected. Nothing was ordered.");
    await expect(receipt).toBeFocused();
    await expect(page.locator('[data-check="decision"]')).toHaveCount(0);
    await expect(planState(page, "check-decision")).toHaveAttribute("data-state", "skipped");
  });

  test("keys: j and k between turns, e opens every tool row, [ and ] between debates", async ({ page }) => {
    await page.goto(`/fund/room/${LIVE}?mock=ok`);
    await expect(steps(page)).toHaveCount(6);
    await page.keyboard.press("j");
    await expect(page.locator('[data-turn="analyst"]').first()).toBeFocused();
    await page.keyboard.press("j");
    await expect(page.locator('[data-check="proposal"]')).toBeFocused();
    await page.keyboard.press("k");
    await expect(page.locator('[data-turn="analyst"]').first()).toBeFocused();
    await page.keyboard.press("e");
    for (const b of await page.locator("[data-tool] > button").all()) await expect(b).toHaveAttribute("aria-expanded", "true");
    await page.keyboard.press("e");
    for (const b of await page.locator("[data-tool] > button").all()) await expect(b).toHaveAttribute("aria-expanded", "false");
    await page.keyboard.press("]");
    await expect(page).toHaveURL(new RegExp(`/fund/room/${SUITE}`));
    await page.keyboard.press("[");
    await expect(page).toHaveURL(new RegExp(`/fund/room/${LIVE}`));
    // The keys are in the shortcuts help.
    await page.keyboard.press("?");
    await expect(page.getByRole("dialog")).toContainText("Agent room: open or close every tool row");
  });

  test("a withheld turn shows as withheld and the debate stops there", async ({ page }) => {
    await page.goto(`/fund/room/${WITHHELD}?mock=ok`);
    await expect(steps(page)).toHaveCount(3);
    const risk = page.locator('[data-turn="risk"]');
    await expect(risk.getByRole("heading")).toHaveText("Withheld");
    await expect(risk.getByRole("button", { name: "Withheld · a figure could not be traced" })).toBeVisible();
    await expect(planState(page, "risk")).toHaveAttribute("data-state", "failed");
    await expect(planState(page, "pm")).toHaveAttribute("data-state", "stopped");
    await expect(page.getByRole("region", { name: "Your decision" })).toHaveCount(0);
  });

  test("a dropped stream says so and reconnects; it never shows half a turn", async ({ page }) => {
    await page.goto(`/fund/room/${RUNNING}?mock=ok`);
    await expect(steps(page)).toHaveCount(2);
    await expect(page.getByRole("status").filter({ hasText: "Risk manager is reading…" })).toBeVisible();
    await expect(planState(page, "risk")).toHaveAttribute("data-state", "current");
    const alert = page.getByRole("alert").filter({ hasText: "The connection to this debate dropped" });
    await expect(alert).toBeVisible({ timeout: 6000 });
    await expect(steps(page)).toHaveCount(2);
    await alert.getByRole("button", { name: "Reconnect" }).click();
    await expect(alert).toHaveCount(0);
    await expect(steps(page)).toHaveCount(6);
    await expect(page.getByRole("region", { name: "Your decision" })).toBeVisible();
  });

  test("an unknown debate says so", async ({ page }) => {
    await page.goto("/fund/room/nope?mock=ok");
    await expect(page.getByRole("main").getByRole("alert")).toContainText("There is no debate with the id nope.");
  });

  test("reduced motion: replayed turns appear without a fade", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto(`/fund/room/${LIVE}?mock=ok`);
    const replay = page.getByRole("group", { name: "Replay" });
    await replay.getByRole("button", { name: "Replay" }).click();
    await replay.getByRole("button", { name: "Pause" }).click();
    await replay.getByRole("button", { name: "Skip to the next" }).click();
    const li = steps(page).last();
    expect(await li.evaluate((el) => getComputedStyle(el).opacity)).toBe("1");
  });

  test("axe at 1440 with every tool row open", async ({ page }) => {
    await page.goto(`/fund/room/${LIVE}?mock=ok`);
    await expect(steps(page)).toHaveCount(6);
    await page.keyboard.press("e");
    await axe(page, "debate 1440");
  });
});

test.describe("phones", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("one column: the debates fold away and the decision bar is one row until you open it", async ({ page }) => {
    await page.goto(`/fund/room/${SUITE}?mock=ok`);
    const nav = page.getByRole("navigation", { name: "Debates" });
    await expect(nav).toBeHidden();
    await page.getByRole("button", { name: "Debates (8)" }).click(); // with WT-69's four recorded debates
    await expect(nav).toBeVisible();
    await page.getByRole("button", { name: "Hide debates" }).click();
    const dock = page.getByRole("region", { name: "Your decision" });
    await expect(dock).toBeVisible();
    const slider = dock.getByRole("slider", { name: "Size, as a share of the fund" });
    await expect(slider).toBeHidden();
    expect((await dock.boundingBox())?.height ?? 999).toBeLessThan(844 / 4);
    await dock.getByRole("button", { name: "Size and reason" }).click();
    await expect(slider).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await axe(page, "debate 390");
  });

  test("the decision bar stays docked on top of the tab bar while you read", async ({ page }) => {
    await page.goto(`/fund/room/${SUITE}?mock=ok`);
    const dock = page.getByRole("region", { name: "Your decision" });
    await expect(dock).toBeVisible();
    // The tab bar holds the window's last strip (WT-74); the dock sits on it.
    const tabsTop = (await page.getByRole("navigation", { name: "Tabs" }).boundingBox())!.y;
    for (const y of [0, 600]) {
      await page.evaluate((top) => window.scrollTo(0, top), y);
      const box = (await dock.boundingBox())!;
      expect(box.y + box.height).toBeLessThanOrEqual(tabsTop + 1);
      expect(box.y + box.height).toBeGreaterThan(tabsTop - 4);
    }
  });
});

test.describe("tablets", () => {
  test.use({ viewport: { width: 1024, height: 768 } });

  test("one column under 1100 px, the decision bar docked to the window", async ({ page }) => {
    await page.goto(`/fund/room/${SUITE}?mock=ok`);
    await expect(page.getByRole("navigation", { name: "Debates" })).toBeHidden();
    const dock = page.getByRole("region", { name: "Your decision" });
    await expect(dock).toBeVisible();
    const box = (await dock.boundingBox())!;
    expect(Math.round(box.y + box.height)).toBeLessThanOrEqual(768);
    expect(box.y + box.height).toBeGreaterThan(768 - 4);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(1024);
  });
});
