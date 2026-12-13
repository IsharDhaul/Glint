import { expect, test, type Page } from "@playwright/test";

test("screener layout: banner, as-of line, universe, sieve, results, drawer", async ({ page }) => {
  await page.goto("/screener?mock=ok");
  await expect(page.getByTestId("synthetic-banner")).toHaveText("Synthetic data: these are not real companies");
  await expect(page.getByText(/Filings as of .* ET\. Prices at the close of/)).toBeVisible();
  // The universe sits behind one control; the excluded count is always visible beside it.
  await expect(page.getByText(/^\d+ excluded$/)).toBeVisible();
  await page.getByRole("button", { name: /^Universe \d+ rules/ }).click();
  const rules = page.getByRole("list", { name: "Universe" });
  await expect(rules).toContainText("Operating companies only");
  await expect(rules).toContainText("Trades at least $1M a day");
  await expect(rules.getByRole("img", { name: /^Locked: Glint only screens companies whose filings include XBRL/ })).toBeVisible();
  await rules.getByRole("button", { name: "Remove universe rule: Trades at least $1M a day" }).click();
  await expect(rules).not.toContainText("Trades at least");
  await page.keyboard.press("Escape");
  await expect(rules).toBeHidden();
  await expect(page.getByRole("list", { name: /Sieve/ })).toContainText("Universe");

  const firstRow = page.locator("tbody tr").first();
  await expect(firstRow).toContainText("SYN");
  await firstRow.click();
  await expect(page.getByRole("dialog")).toContainText("Synthetic Co");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
});

test("the universe panel splits the excluded count by rule, and the parts add up (principle 6)", async ({ page }) => {
  await page.goto("/screener?mock=ok");
  const total = page.getByText(/^[\d,]+ excluded$/);
  await expect(total).toBeVisible();
  const excluded = Number((await total.textContent())!.replace(/\D/g, ""));
  await page.getByRole("button", { name: /^Universe \d+ rules/ }).click();
  const rules = page.getByRole("list", { name: "Universe" });
  const counts = rules.locator("[data-removed-by]");
  await expect(counts.first()).toHaveText(/^[\d,]+ left out$/);
  await expect(rules.locator('[data-removed-by="exchanges"]')).toBeVisible();
  // The scope line is not a rule the API counts.
  await expect(rules.getByRole("listitem").filter({ hasText: "US companies that file with the SEC" }).locator("[data-removed-by]")).toHaveCount(0);
  const parts = (await counts.allTextContents()).map((t) => Number(t.replace(/\D/g, "")));
  expect(parts.reduce((a, b) => a + b, 0)).toBe(excluded);
  await expect(page.locator("#universe-chips + p")).toContainText("counted under the first rule it fails");
});

test("a preset loads its filters, sieve steps and ranking", async ({ page }) => {
  await page.goto("/screener?mock=ok");
  await page.getByRole("button", { name: "Presets" }).click();
  await page.getByRole("menuitem", { name: /Quality compounders/ }).click();
  await expect(page.getByRole("heading", { name: "Quality compounders" })).toBeVisible();
  await expect(page.getByRole("list", { name: /Sieve/ })).toContainText("ROIC ≥ 15.0%");
  await expect(page.getByRole("region", { name: "Ranked by" })).toContainText("ROIC");
  await expect(page.getByText(/Near misses/)).toBeVisible();
});

test("API down and no build show their states", async ({ page }) => {
  await page.goto("/screener?mock=down");
  await expect(page.getByRole("alert").filter({ hasText: "Can't reach the Glint API" }).first()).toBeVisible();
  await page.goto("/screener?mock=nobuild");
  await expect(page.getByRole("alert").filter({ hasText: "glint refresh" }).first()).toBeVisible();
  await page.goto("/screener?mock=ok");
});

// ---------------------------------------------------------------------------------------------
// Home (WT-59; the arrival since WT-73): typing in the bar carries the words to Nebula's composer,
// and the routes the four examples used to open are now the free path under it (CHAT.md C6). Four
// exhibits grow under the cursor (MOTION.md §7); three figures come from the build. Mock mode has
// no Adobe, so the company search and the pitch list are answered for "Adobe" by a fetch patch
// installed before the page's own scripts run; every other request goes to mock mode as usual.

const ADOBE = () => {
  const real = window.fetch.bind(window);
  const urlOf = (input: RequestInfo | URL) => new URL(input instanceof Request ? input.url : String(input), location.href);
  window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = urlOf(input);
    const method = (input instanceof Request ? input.method : init?.method) ?? "GET";
    if (method === "GET" && url.pathname.endsWith("/api/search")) {
      const q = (url.searchParams.get("q") ?? "").toLowerCase();
      if (q === "adobe" || q === "adbe")
        return Response.json({
          build_id: "synthetic",
          query: q,
          results: [{ cik: "0000796343", ticker: "ADBE", name: "ADOBE INC.", exchange: "Nasdaq", sector: "Information Technology", kind: "operating", match: q === "adbe" ? "exact" : "name_prefix", score: 1 }],
        });
    }
    if (method === "GET" && url.pathname.endsWith("/api/pitches")) {
      const body = await (await real(input, init)).json();
      body.pitches.push({ id: "mock-pitch-long", report_id: "stub", ticker: "ADBE", direction: "long", created_at: "2026-01-03T00:00:00Z" });
      return Response.json(body);
    }
    return real(input, init);
  };
};

/** Requests that could start a model or write anything: any /api call that isn't a GET, bar the screener's read. */
function watchWrites(page: Page) {
  const writes: string[] = [];
  page.on("request", (r) => {
    const url = new URL(r.url());
    if (!url.pathname.startsWith("/api/") || r.method() === "GET") return;
    if (`${r.method()} ${url.pathname}` !== "POST /api/screen") writes.push(`${r.method()} ${url.pathname}`);
  });
  return writes;
}

/** The screener loads a preset, then writes its own state into the URL (?s=), so either form is the preset. */
const PRESET_URL = /\/screener\?(preset=quality-compounders$|s=)/;

/** Where a free-path link lands, and the page's heading there. */
const landed = async (page: Page, where: RegExp) => {
  await expect(page).toHaveURL(where, { timeout: 15_000 });
  if (where === PRESET_URL) await expect(page.getByRole("heading", { level: 1 })).toHaveText("Quality compounders");
  // The room arrives by a client-side route: its form is filled all the same, and nothing starts.
  if (/fund\/room\?/.test(where.source)) await expect(page.getByLabel("Ticker")).toHaveValue("ADBE");
};

/** The composer on /nebula holds `text`, focused, with the caret at its end. */
const inComposer = async (page: Page, text: string) => {
  await expect(page).toHaveURL(/\/nebula$/, { timeout: 20_000 });
  const box = page.locator("#nebula-composer");
  await expect(box).toHaveValue(text);
  await expect(box).toBeFocused();
  expect(await box.evaluate((el: HTMLTextAreaElement) => [el.selectionStart, el.selectionEnd])).toEqual([text.length, text.length]);
};

// Each example, and the page the free path under the composer opens for it (the page Home's bar
// used to open itself), with the link's words.
const EXAMPLES: [string, RegExp, RegExp, string][] = [
  ["Find quality compounders under 20x earnings", /^\/screener\?preset=quality-compounders$/, PRESET_URL, "Open the screener with Quality compounders"],
  ["What protects Adobe's margin?", /^\/research\/ADBE$/, /\/research\/ADBE$/, "Open Adobe’s research report"],
  ["Pitch Adobe long, ten slides", /^\/pitches\/mock-pitch-long$/, /\/pitches\/mock-pitch-long$/, "Open the long pitch for Adobe"],
  ["Should the fund buy Adobe?", /^\/fund\/room\?ticker=ADBE&action=buy$/, /\/fund\/room\?ticker=ADBE&action=buy$/, "Open the agent room with Adobe to buy"],
];

test.describe("home", () => {
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(ADOBE);
  });

  test("the hero: line above, headline, lead with the build's count, the bar and four examples, all in the HTML", async ({ page, request }) => {
    const html = await (await request.get("/?mock=ok")).text();
    for (const text of ["Your own Analyst", "Agentic Hedge Fund", "Find quality compounders under 20x earnings", "Should the fund buy Adobe?"]) expect(html).toContain(text);
    await page.goto("/?mock=ok");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Your own Analyst");
    await expect(page.getByText("Nebula, Glint's own Agentic Hedge Fund")).toBeVisible();
    // The lead's figure is the build's own: mock mode's meta says 302 companies (300 drawn, and the coherent pair).
    await expect(page.getByText(/^Nebula screens 302 SEC filers, writes the research and builds the pitch\./)).toBeVisible();
    await expect(page.getByRole("form", { name: "Ask Nebula" }).first()).toBeVisible();
    await expect(page.getByRole("textbox", { name: "Ask Nebula" }).first()).toBeVisible();
    await expect(page.getByRole("list", { name: "Examples" }).first().getByRole("button")).toHaveText(EXAMPLES.map(([t]) => t));
    await expect(page.locator('main [data-backdrop="home-hero"]')).toHaveCount(1);
    await expect(page).toHaveTitle("Glint · Your own Analyst");
  });

  test("both of Home's bars are the composer's width, 672 px (WT-75, Claude's), so the bar only moves on the way (1440)", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/?mock=ok");
    await page.waitForLoadState("networkidle");
    for (const id of ["#ask", "#ask-close"]) expect((await page.locator(`form:has(${id})`).boundingBox())!.width).toBe(672);
    await page.goto("/nebula?mock=ok");
    expect((await page.locator("form:has(#nebula-composer)").boundingBox())!.width).toBe(672);
  });

  for (const [prompt, href, where, link] of EXAMPLES) {
    test(`by mouse: "${prompt}" arrives in the composer and sends nothing; the free path opens the page it used to`, async ({ page }) => {
      const writes = watchWrites(page);
      await page.goto("/?mock=ok");
      await page.waitForLoadState("networkidle");
      await page.getByRole("list", { name: "Examples" }).first().getByRole("button", { name: prompt }).click();
      await inComposer(page, prompt);
      // Under the composer, where the words would open with no model (CHAT.md C6).
      const free = page.locator("[data-free-path] a");
      await expect(free).toHaveAttribute("href", href);
      await expect(free).toHaveText(link);
      await page.waitForLoadState("networkidle");
      expect(writes).toEqual([]);
      await free.click();
      await landed(page, where);
      await page.waitForLoadState("networkidle");
      expect(writes).toEqual([]);
    });

    test(`by keyboard: ⌘K, type "${prompt}": the words arrive in the composer, focused; nothing is sent`, async ({ page }) => {
      const writes = watchWrites(page);
      await page.goto("/?mock=ok");
      await page.waitForLoadState("networkidle");
      await page.keyboard.press("ControlOrMeta+k");
      await expect(page.getByRole("textbox", { name: "Ask Nebula" }).first()).toBeFocused();
      await page.keyboard.type(prompt);
      await inComposer(page, prompt);
      await expect(page.locator("[data-free-path] a")).toHaveAttribute("href", href);
      await page.waitForLoadState("networkidle");
      expect(writes).toEqual([]);
    });
  }

  test("the room opens with the company and the trade filled in, and starts nothing", async ({ page }) => {
    const writes = watchWrites(page);
    await page.goto("/fund/room?ticker=ADBE&action=sell&mock=ok");
    await expect(page.getByLabel("Ticker")).toHaveValue("ADBE");
    await expect(page.getByRole("form", { name: "Start a debate" })).toContainText("Sell a holding");
    await page.getByLabel("Ticker").fill("SYN0001");
    await expect(page.getByLabel("Ticker")).toHaveValue("SYN0001");
    expect(writes).toEqual([]);
  });

  test("no example, chip or line on Home mentions calls while they are hidden (WT-61)", async ({ page }) => {
    await page.goto("/?mock=ok");
    await page.waitForLoadState("networkidle");
    await expect(page.getByRole("main")).not.toContainText(/\bcalls?\b/i);
  });

  test("⌘K focuses the bar; pressed again in the bar, it opens the palette", async ({ page }) => {
    await page.goto("/?mock=ok");
    await page.waitForLoadState("networkidle");
    const input = page.getByRole("textbox", { name: "Ask Nebula" }).first();
    await page.keyboard.press("ControlOrMeta+k");
    await expect(input).toBeFocused();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.keyboard.press("ControlOrMeta+k");
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    // In the closing bar too: ⌘K there opens the palette, it doesn't jump back to the hero.
    const close = page.locator("#ask-close");
    await close.focus();
    await page.keyboard.press("ControlOrMeta+k");
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.keyboard.press("Escape");
    // Elsewhere ⌘K still opens the palette at once.
    await page.goto("/screener?mock=ok");
    await page.waitForLoadState("networkidle");
    await page.keyboard.press("ControlOrMeta+k");
    await expect(page.getByRole("dialog")).toBeVisible();
  });

  test("Add a filing starts a filing request in the bar; typing the company carries it to the composer, and the free path opens the filing", async ({ page }) => {
    await page.goto("/?mock=ok");
    await page.waitForLoadState("networkidle");
    await page.getByRole("button", { name: "Add a filing" }).first().click();
    const input = page.getByRole("textbox", { name: "Ask Nebula" }).first();
    await expect(input).toBeFocused();
    await expect(input).toHaveValue("Read the annual report of ");
    await expect(page).toHaveURL(/\/\?mock=ok$/); // starting it isn't typing: it stays
    await page.keyboard.type("Adobe");
    await inComposer(page, "Read the annual report of Adobe");
    const free = page.locator("[data-free-path] a");
    await expect(free).toHaveAttribute("href", /^\/research\/ADBE\/filing$/);
    await free.click();
    await expect(page).toHaveURL(/\/research\/ADBE\/filing$/, { timeout: 15_000 });
  });
});

/** The scale and the turn of an exhibit's moving frame, from its computed transform. */
const pose = (page: Page, id: string) =>
  page.getByTestId(`exhibit-${id}`).evaluate((el) => {
    const frame = el.firstElementChild as HTMLElement;
    const t = getComputedStyle(frame).transform;
    const m = new DOMMatrixReadOnly(t === "none" ? undefined : t);
    return { scale: Math.hypot(m.m11, m.m12, m.m13), turned: Math.abs(m.m13) + Math.abs(m.m23) > 1e-4, opacity: Number(getComputedStyle(frame).opacity), played: el.getAttribute("data-played") };
  });

test.describe("home exhibits (MOTION.md §7)", () => {
  test("hover: it grows and turns toward the cursor, plays once, the others recede; leaving settles it", async ({ page }) => {
    await page.goto("/?mock=ok");
    await page.waitForLoadState("networkidle");
    const ex = page.getByTestId("exhibit-screen");
    await ex.scrollIntoViewIfNeeded();
    expect((await pose(page, "screen")).played).toBeNull(); // armed, and not played yet
    const box = (await ex.boundingBox())!;
    await page.mouse.move(box.x + box.width * 0.85, box.y + box.height * 0.2, { steps: 4 });
    await expect.poll(async () => (await pose(page, "screen")).scale).toBeGreaterThan(1.03);
    const lifted = await pose(page, "screen");
    expect(lifted.turned).toBe(true);
    expect(lifted.played).toBe("true");
    await expect(ex).toHaveAttribute("data-active", "true");
    for (const other of ["read", "pitch", "debate"]) await expect.poll(async () => (await pose(page, other)).opacity).toBeLessThan(0.72);
    await page.mouse.move(5, box.y + box.height / 2);
    await expect.poll(async () => (await pose(page, "screen")).scale, { timeout: 4000 }).toBeLessThan(1.002);
    expect((await pose(page, "screen")).played).toBe("true"); // the sample holds its end state
    await expect.poll(async () => (await pose(page, "read")).opacity).toBeGreaterThan(0.98);
  });

  test("keyboard focus: it lifts and plays with no turn; the link opens the page", async ({ page }) => {
    await page.goto("/?mock=ok");
    await page.waitForLoadState("networkidle");
    const link = page.getByRole("link", { name: "Open the screener with Quality compounders" });
    // Tab onto it from the link just before, so the browser counts it as keyboard focus.
    await page.getByRole("link", { name: "Open the screener", exact: true }).focus();
    await page.keyboard.press("Tab");
    await expect(link).toBeFocused();
    await expect.poll(async () => (await pose(page, "screen")).scale).toBeGreaterThan(1.03);
    const p = await pose(page, "screen");
    expect(p.turned).toBe(false);
    expect(p.played).toBe("true");
    await page.keyboard.press("Enter");
    await landed(page, PRESET_URL);
  });

  test("touch: no hover state; the sample plays once it is 60% in view", async ({ browser }) => {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
    const page = await context.newPage();
    await page.goto("/?mock=ok");
    await page.waitForLoadState("networkidle");
    const ex = page.getByTestId("exhibit-debate");
    expect(await ex.getAttribute("data-played")).toBeNull();
    await ex.scrollIntoViewIfNeeded();
    await expect(ex).toHaveAttribute("data-played", "true");
    expect((await pose(page, "debate")).scale).toBeLessThan(1.002);
    await context.close();
  });

  test("no layout shift while the page loads: the lead's figure and the bar's line keep their room", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.addInitScript(() => {
      const w = window as unknown as { __shifts: { at: number; what: string }[]; __fontsAt: number };
      w.__shifts = [];
      w.__fontsAt = 0;
      // Fonts are "in" once the frame after they report loaded has been drawn: the swap can land a frame late.
      document.fonts.addEventListener("loadingdone", () => requestAnimationFrame(() => requestAnimationFrame(() => (w.__fontsAt = performance.now()))));
      new PerformanceObserver((list) => {
        // Home's own content: what is inside <main>.
        for (const e of list.getEntries() as (PerformanceEntry & { value: number; hadRecentInput: boolean; sources?: { node?: Node | null }[] })[]) {
          const moved = (e.sources ?? []).map((s) => s.node).filter((n): n is Node => !!n && !!document.querySelector("main")?.contains(n));
          if (!e.hadRecentInput && e.value > 0 && moved.length)
            w.__shifts.push({ at: e.startTime, what: `${e.value.toFixed(4)} ${moved.map((n) => (n instanceof Element ? n : n.parentElement)?.outerHTML?.slice(0, 120)).join(" | ")}` });
        }
      }).observe({ type: "layout-shift", buffered: true });
    });
    await page.goto("/?mock=ok");
    await page.waitForLoadState("networkidle");
    await expect(page.getByText(/^Nebula screens 302 SEC filers/)).toBeVisible();
    await page.waitForTimeout(1500);
    // The shell's web fonts swap in as they load and move the top bar and the headline by a hair on
    // every page (0.006; a follow-up in docs/decisions/WT-59.md). What counts is everything after.
    const shifts = await page.evaluate(() => {
      const w = window as unknown as { __shifts: { at: number; what: string }[]; __fontsAt: number };
      return w.__shifts.filter((s) => s.at > w.__fontsAt).map((s) => s.what);
    });
    expect(shifts).toEqual([]);
  });

  test("the samples' pitch and debate open pages that exist here: the stored ones where they are stored, else the lists", async ({ page }) => {
    await page.goto("/?mock=ok");
    await page.waitForLoadState("networkidle");
    // Mock mode doesn't hold the pitch and debate the samples were frozen from.
    const pitch = page.getByRole("link", { name: "Open the stored pitches", exact: true });
    const debate = page.getByRole("link", { name: "Open the recorded debates", exact: true });
    await expect(pitch).toHaveAttribute("href", "/pitches");
    await expect(debate).toHaveAttribute("href", "/fund/room");
    await expect(page.getByRole("link", { name: "Open the pitches", exact: true })).toHaveAttribute("href", "/pitches");
    for (const [link, where] of [
      [pitch, /\/pitches$/],
      [debate, /\/fund\/room$/],
    ] as const) {
      await link.focus();
      await page.keyboard.press("Enter");
      await expect(page).toHaveURL(where, { timeout: 15_000 });
      await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
      await page.goBack();
      await page.waitForLoadState("networkidle");
    }
  });

  test("with no build: the figures say \u201c\u2014\u201d and why, and the lead names no figure", async ({ page }) => {
    await page.goto("/?mock=nobuild");
    await page.waitForLoadState("networkidle");
    await expect(page.getByText(/^Nebula screens the SEC filers/)).toBeVisible();
    for (const id of ["companies", "metrics", "filings"]) {
      const tile = page.getByTestId(`proof-${id}`);
      await expect(tile).toContainText("—");
      await expect(tile.locator("[title]")).toHaveAttribute("title", /./);
    }
  });

  test("no layout shift from hovering the exhibits or scrolling the page", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/?mock=ok");
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(1500);
    await page.evaluate(() => {
      const w = window as unknown as { __shifts: string[] };
      w.__shifts = [];
      new PerformanceObserver((list) => {
        for (const e of list.getEntries() as (PerformanceEntry & { value: number; hadRecentInput: boolean; sources?: { node?: Node | null }[] })[])
          if (!e.hadRecentInput && e.value > 0) w.__shifts.push(`${e.value.toFixed(4)} ${(e.sources ?? []).map((s) => (s.node as Element | null)?.outerHTML?.slice(0, 80)).join(" | ")}`);
      }).observe({ type: "layout-shift" });
    });
    for (const id of ["screen", "read", "pitch", "debate"]) {
      const ex = page.getByTestId(`exhibit-${id}`);
      await ex.scrollIntoViewIfNeeded();
      const box = (await ex.boundingBox())!;
      await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.7, { steps: 6 });
      await page.waitForTimeout(900);
      await page.mouse.move(box.x + box.width * 0.9, box.y + box.height * 0.1, { steps: 6 });
      await page.waitForTimeout(300);
      await page.mouse.move(2, 450);
    }
    for (let i = 0; i < 12; i++) {
      await page.mouse.wheel(0, i < 6 ? -900 : 900);
      await page.waitForTimeout(120);
    }
    await page.waitForTimeout(600);
    expect(await page.evaluate(() => (window as unknown as { __shifts: string[] }).__shifts)).toEqual([]);
  });

  test("the three figures are the build's: companies, metrics and the filings date match the API", async ({ page }) => {
    await page.goto("/?mock=ok");
    await page.waitForLoadState("networkidle");
    const meta = await page.evaluate(async () => (await fetch("/api/meta")).json());
    const metrics = await page.evaluate(async () => (await fetch("/api/metrics")).json());
    await page.getByRole("list", { name: "From this build" }).scrollIntoViewIfNeeded();
    const fmt = (n: number) => n.toLocaleString("en-US");
    // The screen-reader copy holds the final figure from the start; the shown copy counts up to it.
    await expect(page.getByTestId("proof-companies").locator(".sr-only")).toHaveText(fmt(meta.universe_counts.companies));
    await expect(page.getByTestId("proof-metrics").locator(".sr-only")).toHaveText(fmt(metrics.metrics.length));
    // And what is on screen reaches it, moving sky or still (a software-drawn sky never runs the act).
    const shown = (id: string) => page.getByTestId(id).locator("span[aria-hidden]:not(.invisible)");
    await expect(shown("proof-companies")).toHaveText(fmt(meta.universe_counts.companies));
    await expect(shown("proof-metrics")).toHaveText(fmt(metrics.metrics.length));
    await expect(page.getByTestId("proof-filings")).toContainText(/\d{4}-\d{2}-\d{2}/);
    await expect(page.getByRole("main").locator('[data-provenance="real"]')).toHaveCount(1);
    // Every exhibit carries its label.
    await expect(page.getByRole("main").locator('[data-exhibit] [data-provenance="illustrative"]')).toHaveCount(4);
  });

  test("phones: no sideways scroll", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/?mock=ok");
    await page.waitForLoadState("networkidle");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  });

  test.describe("reduced motion", () => {
    test.use({ reducedMotion: "reduce" });
    test("the samples show their end; hover changes the border and nothing moves (screenshot)", async ({ page }, testInfo) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.goto("/?mock=ok");
      await page.waitForLoadState("networkidle");
      const ex = page.getByTestId("exhibit-screen");
      await ex.scrollIntoViewIfNeeded();
      expect(await ex.getAttribute("data-played")).toBe("true");
      // The funnel's bars are full, with no hover.
      const bars = await ex.locator("ol li span.origin-left").evaluateAll((els) => els.map((e) => getComputedStyle(e).scale));
      expect(bars.length).toBe(6);
      expect(bars.every((s) => s === "none" || s === "1")).toBe(true);
      // And every count on screen is its final figure (the copy screen readers get).
      const counts = await ex.locator("ol li").evaluateAll((rows) =>
        rows.map((r) => [r.querySelector(".num span[aria-hidden]:not(.invisible)")?.textContent, r.querySelector(".num .sr-only")?.textContent]),
      );
      expect(counts.length).toBe(6);
      for (const [shown, final] of counts) expect(shown).toBe(final);
      const before = await ex.boundingBox();
      await page.mouse.move(before!.x + before!.width * 0.9, before!.y + before!.height * 0.1);
      await expect(ex).toHaveAttribute("data-active", "true");
      await page.waitForTimeout(500);
      const p = await pose(page, "screen");
      expect(p.scale).toBeCloseTo(1, 5);
      expect(p.turned).toBe(false);
      expect(await ex.boundingBox()).toEqual(before);
      const shot = await page.screenshot();
      await testInfo.attach("home-reduced-motion", { body: shot, contentType: "image/png" });
      expect(shot.byteLength).toBeGreaterThan(10_000);
    });
  });
});
