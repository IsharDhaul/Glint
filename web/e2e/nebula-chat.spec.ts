import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

// Nebula's chat (WT-72, docs/nebula/CHAT.md). Every /api/nebula route is the mock's (mocks/nebula.ts):
// one scripted reply on a clock, four steps then the answer. The reply is WT-71's export
// (web/mocks/nebula.json): a recorded answer on real Adobe figures, labelled illustrative.
// `?plain=<reason>` ends the reply in that plain view instead.

const Q = "What protects Adobe's margin?";
const SEEDED = "0000000000000000000000000000c701";

async function axe(page: Page, label: string) {
  const res = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const bad = res.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(bad.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`), label).toEqual([]);
}

const composer = (page: Page) => page.locator("#nebula-composer");
const list = (page: Page) => page.getByRole("navigation", { name: "Chats" });

/** The sky's working state, sampled every frame from the start, in order and without repeats. */
const SAMPLE_WORK = () => {
  const w = window as unknown as { __work: string[] };
  w.__work = [];
  const tick = () => {
    const s = (window as unknown as { __glintSky?: { state(): { work: string } } }).__glintSky?.state().work;
    if (s && w.__work.at(-1) !== s) w.__work.push(s);
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
};
const work = (page: Page) => page.evaluate(() => (window as unknown as { __work: string[] }).__work);

/** Shifts of what is inside <main> that no input caused (as home.spec.ts counts them). */
const WATCH_SHIFTS = () => {
  const w = window as unknown as { __shifts: { at: number; what: string }[]; __fontsAt: number };
  w.__shifts = [];
  w.__fontsAt = 0;
  document.fonts.addEventListener("loadingdone", () => requestAnimationFrame(() => requestAnimationFrame(() => (w.__fontsAt = performance.now()))));
  new PerformanceObserver((l) => {
    for (const e of l.getEntries() as (PerformanceEntry & { value: number; hadRecentInput: boolean; sources?: { node?: Node | null }[] })[]) {
      const moved = (e.sources ?? []).map((s) => s.node).filter((n): n is Node => !!n && !!document.querySelector("main")?.contains(n));
      if (!e.hadRecentInput && e.value > 0 && moved.length) w.__shifts.push({ at: e.startTime, what: `${e.value.toFixed(4)} ${moved.map((n) => (n instanceof Element ? n : n.parentElement)?.outerHTML?.slice(0, 120)).join(" | ")}` });
    }
  }).observe({ type: "layout-shift", buffered: true });
};
const shifts = (page: Page) =>
  page.evaluate(() => {
    const w = window as unknown as { __shifts: { at: number; what: string }[]; __fontsAt: number };
    return w.__shifts.filter((s) => s.at > w.__fontsAt).map((s) => s.what);
  });

function watchWrites(page: Page) {
  const writes: string[] = [];
  page.on("request", (r) => {
    const url = new URL(r.url());
    if (url.pathname.startsWith("/api/") && r.method() !== "GET") writes.push(`${r.method()} ${url.pathname}`);
  });
  return writes;
}

async function open(page: Page, query = "") {
  await page.goto(`/nebula?mock=ok${query}`);
  // A new chat takes the caret, except on a touch screen, where a tap on the box does (WT-74).
  if (!(await page.evaluate(() => matchMedia("(pointer: coarse)").matches))) await expect(composer(page)).toBeFocused();
  // The pickers are the last thing the new chat waits for (the cost line waits for words, WT-75).
  await expect(page.getByRole("combobox", { name: "Model" })).toBeVisible();
}

async function ask(page: Page, text = Q) {
  await composer(page).fill(text);
  await composer(page).press("Enter");
  await expect(page).toHaveURL(/\/nebula\/[0-9a-z]+(\?|$)/);
}

const lastReply = (page: Page) => page.locator("[data-reply]").last();

test.describe("desktop", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("a question: four steps as they happen, then the answer with its sources; after a reload it opens as it was", async ({ page }) => {
    await page.addInitScript(SAMPLE_WORK);
    await open(page);
    await ask(page);
    const reply = lastReply(page);
    await expect(reply.locator("[data-you]")).toContainText(Q);
    // The text says the running step while it works.
    await expect(reply.locator("[data-working]")).toContainText(/Looking up “Adobe”|Reading ADBE’s (metrics|annual report)/);
    await expect(reply.locator("[data-step-row][data-done]")).toHaveCount(4, { timeout: 15_000 });
    const answer = reply.locator("[data-answer]");
    await expect(answer).toBeVisible();
    await expect(reply.locator("[data-working]")).toHaveCount(0);
    expect(await reply.locator("[data-step-row]").allInnerTexts()).toEqual([
      "Looked up “Adobe” · 1 match",
      "Read ADBE’s metrics · 24 figures",
      "Read ADBE’s annual report · 34 excerpts",
      "Compared ADBE with its peers · 33 peers, 5 metrics",
    ]);
    // Every cited figure links to its line under Sources, which says where it came from.
    const cites = answer.locator("a[data-cite]");
    await expect(cites).toHaveCount(11);
    const first = cites.first();
    const target = (await first.getAttribute("href"))!.slice(1);
    await expect(answer.locator(`[id="${target}"]`)).toContainText(/accession|market price|computed by Glint/);
    for (const h of ["What I don’t know", "Questions this raises", "Sources"]) await expect(answer.getByRole("heading", { name: h })).toBeVisible();
    await expect(answer.getByText("A choice, not a fact").first()).toBeVisible();
    await expect(answer.locator("[data-action]")).toHaveCount(3);
    await expect(answer.locator("[data-reply-footer]")).toContainText(/Sonnet 5\.5\s*·\s*Medium effort\s*·\s*cost \$0\.04\s*·\s*build 20261211T091610Z/);
    // The sky followed: sent, streaming at the first step, done on the answer.
    const seen = await work(page);
    expect(seen.indexOf("sent")).toBeGreaterThan(-1);
    expect(seen.indexOf("streaming")).toBeGreaterThan(seen.indexOf("sent"));
    expect(seen.indexOf("done")).toBeGreaterThan(seen.indexOf("streaming"));
    expect(seen).not.toContain("failed");

    const url = page.url();
    await page.reload();
    const row = list(page).getByRole("link", { name: Q }).first();
    await expect(row).toHaveAttribute("aria-current", "page");
    await expect(lastReply(page).locator("[data-step-row][data-done]")).toHaveCount(4);
    await expect(lastReply(page).locator("[data-answer] a[data-cite]")).toHaveCount(11);
    expect(page.url()).toBe(url);
  });

  test("the thread is a live region: each step and the answer arrive inside one", async ({ page }) => {
    await open(page);
    await ask(page);
    const reply = lastReply(page);
    await expect(reply.locator('ol[aria-live="polite"] [data-step-row]').first()).toBeVisible();
    await expect(reply.locator('[aria-live="polite"] > [data-answer], [aria-live="polite"] [data-answer]')).toBeVisible({ timeout: 15_000 });
  });

  // WT-75: Claude's new chat. Three cards across the top, the mark and "Let's invest", the box with
  // a still placeholder, the pickers as plain words under it; no example chips.
  test("the new chat: three cards, Let's invest, a still placeholder, no chips; nothing is written", async ({ page }) => {
    const writes = watchWrites(page);
    await open(page);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Let’s invest");
    await expect(page.locator("[data-nebula-mark]")).toBeAttached();
    await expect(composer(page)).toHaveAttribute("placeholder", "How can I help you today?");
    await expect(page.getByRole("list", { name: "Examples" })).toHaveCount(0);
    const cards = page.getByRole("region", { name: "Overview" }).getByRole("link");
    await expect(cards).toHaveCount(3);
    await expect(cards.nth(1)).toHaveAttribute("href", "/fund");
    await expect(cards.nth(2)).toHaveAttribute("href", /^\/fund\/room/);
    // A quiet picker: no outline at rest, one under the pointer.
    const model = page.getByRole("combobox", { name: "Model" });
    const outline = () => model.evaluate((el) => getComputedStyle(el).outlineColor);
    const rest = await outline();
    await model.hover();
    await expect.poll(outline).not.toBe(rest);
    await page.waitForTimeout(400);
    expect(writes).toEqual([]);
    await expect(page).toHaveURL(/\/nebula\?mock=ok$/);
  });

  test("the stock card is the company last opened, with its change over the window", async ({ page }) => {
    await page.goto("/screener/SYN0002?mock=ok");
    // The page's heading comes before the company's data; the visit is noted once the data is in.
    await expect.poll(() => page.evaluate(() => localStorage.getItem("glint.lastCompany.v1"))).toContain('"ticker":"SYN0002"');
    await open(page);
    const card = page.getByRole("region", { name: "Overview" }).getByRole("link").first();
    await expect(card).toHaveAttribute("href", "/screener/SYN0002");
    await expect(card).toHaveAccessibleName(/^Last viewed: SYN0002, .+ (up|down|flat) \d+(\.\d+)?% over \d+ sessions\.$/);
  });

  test("opening the page or a stored chat calls no model and writes nothing", async ({ page }) => {
    const writes = watchWrites(page);
    for (const path of ["/nebula", `/nebula/${SEEDED}`]) {
      await page.goto(`${path}?mock=ok`);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForLoadState("networkidle");
      await page.waitForTimeout(600);
    }
    expect(writes).toEqual([]);
  });

  test("rename and delete by keyboard alone; delete asks for the title", async ({ page }) => {
    await open(page);
    const menu = list(page).getByRole("button", { name: /Rename or delete/ }).first();
    const title = (await list(page).locator("[data-chat]").first().innerText()).trim();
    await menu.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("menuitem", { name: "Rename…" })).toBeFocused();
    await page.keyboard.press("Enter");
    const field = page.getByRole("dialog").getByRole("textbox");
    await expect(field).toBeFocused();
    await page.keyboard.press("ControlOrMeta+a");
    await page.keyboard.type("Adobe's margin, renamed");
    await page.keyboard.press("Enter");
    await expect(list(page).locator("[data-chat]").first()).toHaveText("Adobe's margin, renamed");
    await expect(list(page).getByRole("button", { name: "Rename or delete “Adobe's margin, renamed”" })).toBeFocused();
    expect(title).not.toBe("Adobe's margin, renamed");

    await page.keyboard.press("Enter");
    await page.keyboard.press("ArrowDown");
    await expect(page.getByRole("menuitem", { name: "Delete…" })).toBeFocused();
    await page.keyboard.press("Enter");
    const dialog = page.getByRole("dialog");
    await expect(dialog).toContainText("Adobe's margin, renamed");
    const confirm = dialog.getByRole("button", { name: /^Delete/ });
    await expect(confirm).toBeDisabled();
    await page.keyboard.type("Adobe's margin");
    await expect(confirm).toBeDisabled();
    await page.keyboard.type(", renamed");
    await page.keyboard.press("Enter");
    await expect(list(page).locator("[data-chat]")).toHaveCount(5); // six in the mock, one deleted
    await expect(list(page)).not.toContainText("Adobe's margin, renamed");
    await expect(page.locator("[data-new-chat]")).toBeFocused();
  });

  test("the pickers show the config's options by name, keep the choice, and the cost line follows the model", async ({ page }) => {
    await open(page);
    const model = page.getByRole("combobox", { name: "Model" });
    const effort = page.getByRole("combobox", { name: "Effort" });
    await expect(model).toHaveText("Sonnet 5.5", { useInnerText: true });
    await expect(effort).toHaveText("Medium", { useInnerText: true });
    // An empty box says no cost (WT-75); words in it do.
    await expect(page.locator("[data-cost-line]")).toHaveCount(0);
    await composer(page).fill("What protects Adobe's margin?");
    await expect(page.locator('[data-cost-line="estimate"]')).toHaveText("About $0.02 a reply with Sonnet 5.5: the average of its 3 replies in your recent chats this month.");
    const width = (await model.boundingBox())!.width;

    await model.focus();
    await page.keyboard.press("Enter");
    expect(await page.getByRole("option").allInnerTexts()).toEqual(["Haiku 5.5", "Sonnet 5.5", "Opus 5.5"]);
    await page.getByRole("option", { name: "Opus 5.5" }).click();
    await expect(model).toHaveText("Opus 5.5", { useInnerText: true });
    expect((await model.boundingBox())!.width).toBe(width);
    await expect(page.locator('[data-cost-line="cap"]')).toHaveText("No reply with Opus 5.5 in your recent chats this month to average. A reply stops at $1.00, the cap on one reply.");

    await effort.click();
    expect(await page.getByRole("option").allInnerTexts()).toEqual(["Low", "Medium", "High", "Extra high", "Max"]);
    await page.getByRole("option", { name: "Extra high" }).click();
    await expect(effort).toHaveText("Extra high", { useInnerText: true });

    await page.reload();
    await expect(page.getByRole("combobox", { name: "Model" })).toHaveText("Opus 5.5", { useInnerText: true });
    await expect(page.getByRole("combobox", { name: "Effort" })).toHaveText("Extra high", { useInnerText: true });
    // A reply is sent with the choice and says it.
    await ask(page);
    await expect(lastReply(page).locator("[data-reply-footer]")).toContainText(/Opus 5\.5\s*·\s*Extra high effort/, { timeout: 15_000 });
  });

  const PLAINS = [
    ["no_api_key", "No model key is set", 0],
    ["monthly_budget", "This month’s model budget is spent", 0],
    ["run_budget", "This reply reached its cost cap", 2],
    ["refusal", "The model declined to answer", 0],
    ["grounding_failed", "A figure in the answer couldn’t be traced", 4],
  ] as const;
  for (const [reason, title, steps] of PLAINS) {
    test(`plain view, ${reason}: it says why, what it read, and offers the free path`, async ({ page }) => {
      await page.addInitScript(SAMPLE_WORK);
      await open(page, `&plain=${reason}`);
      if (reason === "no_api_key") await expect(page.locator('[data-cost-line="no_key"]')).toContainText("No model key is set");
      if (reason === "monthly_budget") await expect(page.locator('[data-cost-line="budget"]')).toContainText(/budget/);
      await ask(page);
      const plain = lastReply(page).locator(`[data-plain="${reason}"]`);
      await expect(plain).toBeVisible({ timeout: 15_000 });
      await expect(plain.getByRole("heading", { name: title })).toBeVisible();
      expect((await plain.locator("p").first().innerText()).length).toBeGreaterThan(30);
      await expect(lastReply(page).locator("[data-step-row][data-done]")).toHaveCount(steps);
      await expect(plain.locator("[data-free-path] a")).toHaveAttribute("href", /^\/screener|^\/research|^\/pitches|^\/fund/);
      expect(await work(page)).toContain("failed");
    });
  }

  test("Ask Nebula in the top bar opens the page and focuses the composer, from a chat and from elsewhere", async ({ page }) => {
    await page.goto(`/nebula/${SEEDED}?mock=ok`);
    await expect(lastReply(page).locator("[data-answer]")).toBeVisible();
    await page.getByRole("banner").getByRole("link", { name: "Ask Nebula" }).click();
    await expect(page).toHaveURL(/\/nebula$/);
    await expect(composer(page)).toBeFocused();
    await page.goto("/screener?mock=ok");
    await page.getByRole("banner").getByRole("link", { name: "Ask Nebula" }).click();
    await expect(page).toHaveURL(/\/nebula$/);
    await expect(composer(page)).toBeFocused();
  });

  test("Enter sends, Shift+Enter is a new line, and the composer grows to eight lines then scrolls", async ({ page }) => {
    await open(page);
    const box = composer(page);
    const h0 = (await box.boundingBox())!.height;
    await box.press("Shift+Enter");
    await box.press("Shift+Enter");
    await expect(box).toHaveValue("\n\n");
    const h3 = (await box.boundingBox())!.height;
    expect(h3).toBeGreaterThan(h0 * 2);
    for (let i = 0; i < 12; i++) await box.press("Shift+Enter");
    const h = (await box.boundingBox())!.height;
    expect(h).toBeLessThan(h0 * 9);
    expect(await box.evaluate((el) => el.scrollHeight > el.clientHeight)).toBe(true);
    await expect(page).toHaveURL(/\/nebula\?mock=ok$/);
  });

  test("no layout shift: list loading, first step, answer landing, picker change, composer growing", async ({ page }) => {
    await page.addInitScript(WATCH_SHIFTS);
    await open(page);
    await page.waitForTimeout(800);
    await ask(page);
    await expect(lastReply(page).locator("[data-answer]")).toBeVisible({ timeout: 15_000 });
    await page.waitForTimeout(600);
    const model = page.getByRole("combobox", { name: "Model" });
    await model.click();
    await page.getByRole("option", { name: "Haiku 5.5" }).click();
    await page.waitForTimeout(400);
    for (let i = 0; i < 4; i++) await composer(page).press("Shift+Enter");
    await page.waitForTimeout(800);
    expect(await shifts(page)).toEqual([]);
  });

  // A shift right after input is not counted by the observer (hadRecentInput), so the two moves the
  // person makes are checked by position: nothing above the composer moves as it grows, and a
  // picker's new label moves nothing beside it.
  test("growing the composer and changing a picker move nothing else", async ({ page }) => {
    await page.goto(`/nebula/${SEEDED}?mock=ok`);
    await expect(lastReply(page).locator("[data-answer]")).toBeVisible();
    await page.waitForTimeout(600);
    const top = async () => {
      const h1 = (await page.getByRole("heading", { level: 1 }).boundingBox())!;
      const you = (await lastReply(page).locator("[data-you]").boundingBox())!;
      return [h1.y, you.y];
    };
    const send = page.getByRole("button", { name: /send/i }).last();
    const before = await top();
    const sendAt = (await send.boundingBox())!.x;
    await composer(page).focus();
    for (let i = 0; i < 5; i++) await composer(page).press("Shift+Enter");
    await page.waitForTimeout(300);
    expect(await top()).toEqual(before);
    const effort = page.getByRole("combobox", { name: "Effort" });
    const effortAt = (await effort.boundingBox())!;
    await page.getByRole("combobox", { name: "Model" }).click();
    await page.getByRole("option", { name: "Haiku 5.5" }).click();
    await page.waitForTimeout(300);
    expect((await effort.boundingBox())!).toEqual(effortAt);
    expect((await send.boundingBox())!.x).toBe(sendAt);
  });

  test("the cost line says one thing on load: it waits for the earlier chats instead of changing its mind", async ({ page }) => {
    await page.addInitScript(() => {
      const w = window as unknown as { __lines: string[] };
      w.__lines = [];
      new MutationObserver(() => {
        const t = document.querySelector("[data-cost-line]")?.textContent ?? "";
        if (t && w.__lines.at(-1) !== t) w.__lines.push(t);
      }).observe(document, { subtree: true, childList: true, characterData: true });
    });
    await page.goto("/nebula?mock=ok");
    await composer(page).fill("What protects Adobe's margin?");
    await expect(page.locator("[data-cost-line]")).toBeVisible();
    await page.waitForTimeout(800);
    expect(await page.evaluate(() => (window as unknown as { __lines: string[] }).__lines)).toEqual(["About $0.02 a reply with Sonnet 5.5: the average of its 3 replies in your recent chats this month."]);
  });

  test("switching chats keeps the list in place: no remount, no fade", async ({ page }) => {
    await open(page);
    await list(page).evaluate((el) => el.setAttribute("data-kept", ""));
    const rows = list(page).locator("[data-chat]");
    await rows.nth(1).click();
    await expect(page).toHaveURL(/\/nebula\/0+c702$/);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Find quality compounders and tell me who nearly made it");
    await rows.nth(0).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(Q);
    await page.goBack();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Find quality compounders and tell me who nearly made it");
    await expect(list(page)).toHaveAttribute("data-kept", "");
    expect(await list(page).evaluate((el) => getComputedStyle(el).viewTransitionName)).toBe("nebula-chats");
  });

  test("axe at 1440: the empty page, and a chat with every step open", async ({ page }) => {
    await open(page);
    await axe(page, "empty 1440");
    await page.goto(`/nebula/${SEEDED}?mock=ok`);
    await expect(lastReply(page).locator("[data-answer]")).toBeVisible();
    // Every step that printed something opens; a step with nothing to open (a company lookup) has a disabled row.
    for (const b of await lastReply(page).locator("[data-step-row] button:enabled").all()) await b.click();
    await expect(lastReply(page).locator('[data-step-row] button[aria-expanded="true"]')).toHaveCount(3);
    await axe(page, "chat 1440");
  });
});

test.describe("phone", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("the list folds behind a button; a question gets its answer; no sideways scroll; axe", async ({ page }) => {
    await open(page);
    await expect(list(page)).toBeHidden();
    const toggle = page.getByRole("button", { name: /^Chats \(6\)$|^Hide chats$/ });
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    await toggle.click();
    await expect(list(page)).toBeVisible();
    await expect(toggle).toHaveText("Hide chats");
    await toggle.click();
    await expect(list(page)).toBeHidden();
    await axe(page, "empty 390");
    await composer(page).focus();
    await ask(page);
    await expect(lastReply(page).locator("[data-answer]")).toBeVisible({ timeout: 15_000 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await axe(page, "chat 390");
  });


  test("no layout shift at 390 from the first step to the answer", async ({ page }) => {
    await page.addInitScript(WATCH_SHIFTS);
    await open(page);
    await page.waitForTimeout(800);
    await ask(page);
    await expect(lastReply(page).locator("[data-answer]")).toBeVisible({ timeout: 15_000 });
    await page.waitForTimeout(600);
    expect(await shifts(page)).toEqual([]);
  });
});

test.describe("reduced motion", () => {
  test.use({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });

  test("final states at once: no composer glide, a still sky, steps fully shown", async ({ page }) => {
    await open(page);
    await expect(page.locator("html")).toHaveAttribute("data-sky", "still");
    await composer(page).fill(Q);
    await composer(page).press("Enter");
    await expect(page).toHaveURL(/\/nebula\/[0-9a-z]+(\?|$)/);
    // The composer is at the foot on the next frame: no glide in between.
    const form = page.locator("form").filter({ has: composer(page) });
    const y1 = (await form.boundingBox())!.y;
    await page.waitForTimeout(120);
    const y2 = (await form.boundingBox())!.y;
    expect(y2).toBe(y1);
    expect(y1).toBeGreaterThan(600);
    await expect(lastReply(page).locator("[data-answer]")).toBeVisible({ timeout: 15_000 });
    const opacities = await lastReply(page).locator('ol[aria-live] > li').evaluateAll((els) => els.map((e) => getComputedStyle(e).opacity));
    expect(opacities.every((o) => o === "1")).toBe(true);
  });
});

test.describe("phone, touch", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

  test("the tab bar's Nebula opens a new chat from a chat, and leaves the keyboard down until the box is tapped (WT-74)", async ({ page }) => {
    await page.goto(`/nebula/${SEEDED}?mock=ok`);
    await page.waitForLoadState("networkidle");
    const tabs = page.getByRole("navigation", { name: "Tabs" });
    await tabs.getByRole("link", { name: "Nebula" }).tap();
    await expect(page).toHaveURL(/\/nebula(\?|$)/);
    await expect(composer(page)).not.toBeFocused();
    await expect(tabs).toBeVisible();
    await composer(page).tap();
    await expect(composer(page)).toBeFocused();
    await expect(tabs).toBeHidden();
  });
});
