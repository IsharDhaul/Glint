import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

// Nebula's record (WT-69): the scorecard on /fund, a holding's thesis, holding reviews and no-action
// debates in the agent room. The room mock is hand-built from recorded debates (mocks/room.ts).
// The lessons queue (WT-67): /fund/lessons, reached from /fund, served from the engine's export.

const HOLD = "000000000000000000000000b2d05e28";
const REVIEW_TRADE = "000000000000000000000000ee6b2894";
const FORCED = "00000000000000000000000000000691";

async function axe(page: Page, label: string) {
  const res = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const bad = res.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(bad.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`), label).toEqual([]);
}

const scorecard = (page: Page) => page.locator('[data-panel="scorecard"]');

test.describe("desktop", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("the scorecard: too early to tell, shadow books on the chart, the fund marked, notices in words", async ({ page }) => {
    await page.goto("/fund?mock=ok");
    const card = scorecard(page);
    await expect(card.getByRole("heading", { name: "Scorecard" })).toBeVisible();
    await expect(card.getByRole("note")).toContainText("Too early to tell");
    await expect(card.getByRole("note")).toContainText("5 matured decisions (the scorecard waits for 20)");
    await expect(card.locator("figcaption")).toContainText("Shadow books, not a backtest");
    await expect(card.getByRole("figure")).toContainText("They are not backtests.");
    await expect(card.locator('[data-book="fund"]')).toContainText("9.0%");
    await expect(card.locator('[data-book="spy"]')).toContainText("17.0%");
    await expect(card).toContainText("Equal-weight screen (shadow book): Screen runs carried forward. 114 sessions had no new screen run");
    await expect(card).toContainText("How Nebula decides");
    await expect(card).not.toContainText(/not investment advice|educational tool/i);
    // A fold opens by keyboard.
    const fold = card.getByRole("button", { name: "Conviction against outcome" });
    await fold.focus();
    await page.keyboard.press("Enter");
    await expect(fold).toHaveAttribute("aria-expanded", "true");
    await expect(card).toContainText("Conviction is not a probability");
    await axe(page, "/fund");
  });

  test("a holding opens to Nebula's latest thesis, with where it came from", async ({ page }) => {
    await page.goto("/fund?mock=ok");
    const row = page.locator('[data-thesis="SYN0001"]');
    const open = row.getByRole("button", { name: "Nebula's thesis on SYN0001" });
    await open.focus();
    await page.keyboard.press("Enter");
    await expect(row).toContainText("What it doesn't know");
    await expect(row).toContainText("Which set of figures is right");
    await expect(row).toContainText("ended with no action: conflicting filings");
    await expect(row).toContainText("Illustrative");
    await expect(row.getByRole("link", { name: /the debate of/ })).toHaveAttribute("href", "/fund/room/00000000000000000000000000000692");
    // A holding no debate speaks to has no thesis row at all.
    await expect(page.locator('[data-thesis="SYN0003"]')).toHaveCount(0);
  });

  test("a hold is one row in the list and the transcript, opening to its turn", async ({ page }) => {
    await page.goto("/fund/room?mock=ok");
    const nav = page.getByRole("navigation", { name: "Debates" });
    await expect(nav.locator(`[data-debate="${HOLD}"]`)).toContainText("Held · no new evidence");
    await expect(nav.locator(`[data-debate="${FORCED}"]`)).toContainText("No action · below the probability threshold");
    await expect(nav.locator(`[data-debate="${REVIEW_TRADE}"]`)).toContainText("Review · Waiting for you");
    await nav.locator(`[data-debate="${HOLD}"]`).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Should the fund keep holding ADBE?");
    await expect(page.getByRole("region", { name: "Why this review" })).toContainText("On schedule. Not reviewed since 2026-11-17");
    const row = page.getByRole("button", { name: /Held ADBE · no new evidence/ });
    await expect(row).toHaveAttribute("aria-expanded", "false");
    await expect(page.locator("[data-turn]")).toBeHidden();
    await row.focus();
    await page.keyboard.press("Enter");
    const turn = page.locator('[data-turn="analyst"]');
    await expect(turn).toBeVisible();
    await expect(turn.getByRole("heading")).toHaveText("Holds");
    await expect(turn).toContainText("Analyst reviews");
    await expect(turn).toContainText("Held: nothing is new since the last review.");
    await expect(turn).toContainText("58.0% Nebula's estimate");
    // The room's keys open a closed hold before acting on its turn.
    await page.reload();
    await expect(page.getByRole("button", { name: /Held ADBE/ })).toHaveAttribute("aria-expanded", "false");
    await page.keyboard.press("j");
    await expect(page.getByRole("button", { name: /Held ADBE/ })).toHaveAttribute("aria-expanded", "true");
    await expect(page.locator('[data-turn="analyst"]')).toBeFocused();
    // The plan stops where the hold ended it.
    await expect(page.locator('[data-plan="propose"]')).toContainText("Held");
    await expect(page.locator('[data-plan="decide"]')).toHaveAttribute("data-state", "stopped");
    await axe(page, "hold");
  });

  test("a forced no action shows the threshold from its record, and labels the estimate", async ({ page }) => {
    await page.goto(`/fund/room/${FORCED}?mock=ok`);
    const na = page.locator("[data-no-action]");
    await expect(na).toHaveAttribute("data-forced", "true");
    await expect(na).toContainText("No action: the thesis is less likely than the fund's threshold asks.");
    await expect(na).toContainText("52.0% (Nebula's estimate), is below the fund's threshold of 55.0%");
    await expect(page.locator('[data-plan="check-revision"]')).toHaveAttribute("data-state", "stopped");
  });

  test("a trade from a review reads like any debate, with its triggers and the evidence it cites", async ({ page }) => {
    await page.goto(`/fund/room/${REVIEW_TRADE}?mock=ok`);
    await expect(page.getByRole("region", { name: "Why this review" }).locator("[data-trigger]")).toHaveCount(4);
    const analyst = page.locator('[data-turn="analyst"]');
    await expect(analyst.getByRole("heading")).toHaveText("Proposes trimming to 2.0% of the fund");
    await expect(analyst.getByRole("group", { name: "Evidence it cites" }).getByRole("link")).toHaveCount(4);
    await expect(analyst.locator("[data-estimate]").first()).toHaveText("Nebula's estimate");
    await expect(page.getByRole("region", { name: "Your decision" })).toBeVisible();
  });

  test("a holding's next review: the engine's reason with no date on /fund, and under 'Why this review' in the room", async ({ page }) => {
    // The illustrative fund's orders have no decision on record, so the engine gives every holding
    // no date, with its reason (web/mocks/fund_next_reviews.json). Nothing on the page makes one up.
    await page.goto("/fund?mock=ok");
    const fold = page.locator('[data-next-review-fold="SYN0003"]');
    const open = fold.getByRole("button", { name: "Next review of SYN0003" });
    await open.focus();
    await page.keyboard.press("Enter");
    const next = fold.locator('[data-next-review="SYN0003"]');
    await expect(next).toContainText("Next review: no date");
    await expect(next).toContainText("Held with no decision on record: nothing to review it by.");
    await expect(next).not.toContainText(/\d{4}-\d{2}-\d{2}/);
    // The holding with a thesis carries it in its thesis panel, after the last review.
    const thesis = page.locator('[data-thesis="SYN0001"]');
    await thesis.getByRole("button", { name: "Nebula's thesis on SYN0001" }).click();
    await expect(thesis.locator('[data-next-review="SYN0001"]')).toContainText("Next review: no date");
    await axe(page, "/fund with the next review open");
    // In the room, a review of a name the fund doesn't hold now says it has no next review.
    await page.goto(`/fund/room/${REVIEW_TRADE}?mock=ok`);
    const why = page.getByRole("region", { name: "Why this review" });
    await expect(why.locator('[data-next-review="ADBE"]')).toContainText("doesn't list ADBE: it lists the fund's holdings only, so ADBE has no next review.");
  });

  test("the lessons queue: approve with a confirm, cited decisions, the empty state's reason", async ({ page }) => {
    await page.goto("/fund?mock=ok");
    await page.getByRole("link", { name: "Lessons", exact: true }).click();
    await page.waitForURL("**/fund/lessons");
    await expect(page.getByRole("heading", { level: 1, name: "Lessons" })).toBeVisible();
    const waiting = page.getByRole("region", { name: "Waiting for you" });
    const proposed = waiting.locator('[data-lesson][data-status="proposed"]').first();
    await expect(proposed).toContainText("Cites 5 matured decisions");
    await expect(proposed.getByRole("link", { name: /^ADBE · buy · / })).toBeVisible();
    await expect(page.getByRole("region", { name: "Active" })).toHaveCount(0); // none approved yet
    // After a client-side navigation Next sets the title a moment later: axe reads it.
    await expect(page).toHaveTitle("Lessons · Glint");
    await axe(page, "/fund/lessons");
    // Approval is a deliberate act: a confirm that says what it does, then the lesson is active.
    await proposed.getByRole("button", { name: "Approve" }).click();
    const dialog = page.getByRole("dialog", { name: "Approve this lesson?" });
    await expect(dialog).toContainText("never changes a limit");
    await axe(page, "/fund/lessons with the confirm open");
    await dialog.getByRole("button", { name: "Approve the lesson" }).click();
    await expect(dialog).toHaveCount(0);
    await expect(waiting.locator("[data-lessons-empty]")).toBeVisible();
    const active = page.getByRole("region", { name: "Active" }).locator('[data-status="active"]');
    await expect(active).toHaveCount(1);
    await expect(active).toContainText("90 days left");
    await expect(active.locator("[data-provenance]")).toContainText("a model's words");
    // Retire is final, through its own confirm; the lesson moves to Past.
    await active.getByRole("button", { name: "Retire" }).click();
    const retire = page.getByRole("dialog", { name: "Retire this lesson?" });
    await expect(retire).toContainText("can't be approved again");
    await retire.getByRole("button", { name: "Retire the lesson" }).click();
    await expect(retire).toHaveCount(0);
    await expect(page.getByRole("region", { name: "Past" }).locator('[data-status="retired"]')).toHaveCount(1);
    await expect(page.getByRole("region", { name: "Active" })).toHaveCount(0);
    // The illustrative fund's own queue is empty, and says why.
    await page.goto("/fund/lessons?mock=empty");
    await expect(page.locator("[data-lessons-empty]")).toContainText("No reflection has run yet");
  });
});

test.describe("phone", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("the scorecard and a hold at 390 are axe clean, the table scrolls in its well", async ({ page }) => {
    await page.goto("/fund?mock=ok");
    await expect(scorecard(page).getByRole("region", { name: "Each book's figures" })).toBeVisible();
    await axe(page, "/fund at 390");
    await page.goto(`/fund/room/${HOLD}?mock=ok`);
    await page.getByRole("button", { name: /Held ADBE/ }).click();
    await expect(page.locator('[data-turn="analyst"]')).toBeVisible();
    await axe(page, "hold at 390");
  });
});

test.describe("reduced motion", () => {
  test.use({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });

  test("shows final states: the scorecard at full strength, the thesis open at once", async ({ page }) => {
    await page.goto("/fund?mock=ok");
    const card = scorecard(page);
    await card.scrollIntoViewIfNeeded();
    await expect.poll(() => card.evaluate((el) => getComputedStyle(el).opacity)).toBe("1");
    await page.getByRole("button", { name: "Nebula's thesis on SYN0001" }).click();
    await expect(page.locator('[data-thesis="SYN0001"]')).toContainText("What it doesn't know");
  });
});
