import { expect, type Page, test } from "@playwright/test";

// The arrival at Nebula (WT-73, docs/design/MOTION.md §9a): typing in Home's bar carries you to
// /nebula with your words in the composer. Typing is never blocked and no keystroke is lost; the
// trip sends nothing.
//
// Full Chromium, which draws with the GPU where there is one, as a reader's browser does: there the
// sky moves and the arrival plays (the default headless shell draws in software, where the sky
// stands still and the route changes at once, MOTION.md §11). Reduced motion is tested beside it.
test.use({ channel: "chromium" });

/** Forty characters, typed with no delay between keys. */
const FORTY = "What protects Adobe's margin over time??";

const composer = (page: Page) => page.locator("#nebula-composer");
const homeBar = (page: Page) => page.locator("#ask");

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

async function openHome(page: Page) {
  await page.goto("/?mock=ok");
  await page.waitForLoadState("networkidle");
}

/** The composer holds `text`, has focus, and the caret sits at its end. */
async function landedWith(page: Page, text: string) {
  await expect(page).toHaveURL(/\/nebula$/, { timeout: 20_000 });
  await expect(composer(page)).toHaveValue(text);
  await expect(composer(page)).toBeFocused();
  const caret = await composer(page).evaluate((el: HTMLTextAreaElement) => [el.selectionStart, el.selectionEnd]);
  expect(caret).toEqual([text.length, text.length]);
}

test.describe("the arrival", () => {
  test("forty characters typed with no delay on Home all arrive in the composer, focused, caret at the end; nothing is sent", async ({ page }) => {
    const writes = watchWrites(page);
    await openHome(page);
    await homeBar(page).focus();
    await page.keyboard.type(FORTY);
    await landedWith(page, FORTY);
    await page.waitForLoadState("networkidle");
    expect(writes).toEqual([]);
  });

  test("a paste travels, whole", async ({ page }) => {
    await openHome(page);
    await homeBar(page).focus();
    await page.keyboard.insertText("Pitch Adobe long, ten slides");
    await landedWith(page, "Pitch Adobe long, ten slides");
  });

  test("an input method composes on Home, and the composed text arrives whole", async ({ page }) => {
    await openHome(page);
    await homeBar(page).focus();
    const cdp = await page.context().newCDPSession(page);
    await cdp.send("Input.imeSetComposition", { text: "に", selectionStart: 1, selectionEnd: 1 });
    await cdp.send("Input.imeSetComposition", { text: "にほん", selectionStart: 3, selectionEnd: 3 });
    // Still composing: still on Home.
    await page.waitForTimeout(400);
    await expect(page).toHaveURL(/\/\?mock=ok$/);
    await cdp.send("Input.insertText", { text: "日本" });
    await landedWith(page, "日本");
  });

  test("a shortcut and a deletion stay on Home", async ({ page }) => {
    await openHome(page);
    await homeBar(page).focus();
    await page.keyboard.press("ControlOrMeta+a");
    await page.keyboard.press("Backspace");
    await page.keyboard.press("Shift+Enter");
    await page.waitForTimeout(500);
    await expect(page).toHaveURL(/\/\?mock=ok$/);
  });

  test("the closing bar at the foot of Home travels too", async ({ page }) => {
    await openHome(page);
    await page.locator("#ask-close").focus();
    await page.keyboard.type("Find quality compounders");
    await landedWith(page, "Find quality compounders");
  });

  test("a chip travels with its words and sends nothing; typing carries on in the composer", async ({ page }) => {
    const writes = watchWrites(page);
    await openHome(page);
    await page.getByRole("list", { name: "Examples" }).first().getByRole("button", { name: "Should the fund buy Adobe?" }).click();
    await landedWith(page, "Should the fund buy Adobe?");
    await page.keyboard.type(" At what size?");
    await expect(composer(page)).toHaveValue("Should the fund buy Adobe? At what size?");
    await page.waitForLoadState("networkidle");
    expect(writes).toEqual([]);
  });

  test("a second trigger while travelling is ignored: two quick chip clicks make one trip", async ({ page }) => {
    await openHome(page);
    // Both clicks in one task, so the second lands on Home before the route can change (a later one
    // could land on /nebula's own chip, which rightly fills the composer): the first chip's words
    // arrive, and the history has one entry for the trip.
    await page.getByRole("list", { name: "Examples" }).first().evaluate((list) => {
      const chip = (name: string) => [...list.querySelectorAll("button")].find((b) => b.textContent?.trim() === name)!;
      chip("Pitch Adobe long, ten slides").click();
      chip("What protects Adobe's margin?").click();
    });
    await landedWith(page, "Pitch Adobe long, ten slides");
    await page.goBack();
    await expect(page).toHaveURL(/\/\?mock=ok$/);
  });

  test.describe("reduced motion", () => {
    test.use({ reducedMotion: "reduce" });
    test("forty characters typed with no delay arrive the same", async ({ page }) => {
      await openHome(page);
      await homeBar(page).focus();
      await page.keyboard.type(FORTY);
      await landedWith(page, FORTY);
    });
  });
});

// React can put /nebula in the document and then wait, up to 500 ms, before it runs the layout
// effects in which the composer takes the words and the focus: for a font the new page starts to
// load (react-dom's startViewTransition). Home's box is gone by then. /nebula's greeting is in a
// weight Home doesn't load, and Chromium starts that font inside React's check only where
// `documentElement.clientHeight` forces layout: with classic scrollbars (Linux, Windows), not
// macOS's overlay ones. So CI lost keys from the middle of the text and no Mac did
// (docs/decisions/WT-73.md, 2026-12-19). The wait is played here on every platform: `fonts.status`
// says "loading" once the composer is in the document, and `fonts.ready` waits for the test.
const HOLD_FONTS = () => {
  const w = window as unknown as { __fonts: { waited: boolean; release: () => void; inWait?: () => void } };
  let release = () => {};
  const held = new Promise<void>((ok) => (release = ok));
  w.__fonts = { waited: false, release };
  const fonts = document.fonts;
  const status = Object.getOwnPropertyDescriptor(FontFaceSet.prototype, "status")!.get!;
  const ready = Object.getOwnPropertyDescriptor(FontFaceSet.prototype, "ready")!.get!;
  Object.defineProperty(fonts, "status", {
    get() {
      if (w.__fonts.waited || !document.getElementById("nebula-composer")) return status.call(fonts);
      w.__fonts.waited = true;
      // The next task: React's update has returned by then, and the wait has only begun.
      setTimeout(() => w.__fonts.inWait?.(), 0);
      return "loading";
    },
  });
  Object.defineProperty(fonts, "ready", { get: () => (w.__fonts.waited ? held.then(() => fonts) : ready.call(fonts)) });
};
/**
 * React has put /nebula in the document and is waiting for the font. Polled on a timer: no
 * animation frame runs while a view transition's update is held, and React gives up at 500 ms.
 */
const fontWait = (page: Page) => page.waitForFunction(() => (window as unknown as { __fonts: { waited: boolean } }).__fonts.waited, null, { polling: 10 });
const releaseFonts = (page: Page) => page.evaluate(() => (window as unknown as { __fonts: { release: () => void } }).__fonts.release());

test.describe("React waits for a font before the composer lands", () => {
  for (const reduced of [false, true]) {
    test(`keys pressed in the wait reach the composer, in order${reduced ? " (reduced motion)" : ""}`, async ({ page }) => {
      if (reduced) await page.emulateMedia({ reducedMotion: "reduce" });
      await page.addInitScript(HOLD_FONTS);
      await openHome(page);
      await homeBar(page).focus();
      await page.keyboard.type(FORTY.slice(0, 8));
      await fontWait(page);
      // Home's box is gone and the composer's layout effect hasn't run: these keys used to go to <body>.
      await page.keyboard.type(FORTY.slice(8, 16));
      await expect(composer(page)).toHaveValue(FORTY.slice(0, 16));
      await expect(composer(page)).toBeFocused();
      await releaseFonts(page);
      await page.keyboard.type(FORTY.slice(16));
      await landedWith(page, FORTY);
    });
  }

  test("a paste in the wait arrives whole, between what was typed before and after", async ({ page }) => {
    await page.addInitScript(HOLD_FONTS);
    await openHome(page);
    await homeBar(page).focus();
    await page.keyboard.type("Pitch ");
    await fontWait(page);
    // A paste presses no key the page could catch: only a focused text box takes it.
    await page.keyboard.insertText("Adobe long");
    await releaseFonts(page);
    await page.keyboard.type(", ten slides");
    await landedWith(page, "Pitch Adobe long, ten slides");
  });

  test("Enter pressed in the wait sends nothing, and the words stay", async ({ page }) => {
    const writes = watchWrites(page);
    await page.addInitScript(HOLD_FONTS);
    // Pressed in the page, as the wait begins: a key from the test can arrive after React's 500 ms
    // limit, when the composer has landed and Enter rightly sends.
    await page.addInitScript(() => {
      const w = window as unknown as { __fonts: { inWait?: () => void }; __enterOn?: string };
      w.__fonts.inWait = () => {
        const el = document.activeElement!;
        w.__enterOn = el.id;
        el.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
      };
    });
    await openHome(page);
    await homeBar(page).focus();
    await page.keyboard.type("Hello");
    await fontWait(page);
    await expect.poll(() => page.evaluate(() => (window as unknown as { __enterOn?: string }).__enterOn)).toBe("nebula-composer");
    await page.keyboard.type(" there");
    await releaseFonts(page);
    await landedWith(page, "Hello there");
    await page.waitForLoadState("networkidle");
    expect(writes).toEqual([]);
  });
});

/**
 * Every animation of the arrival's view transitions, as the page ran them: read when each
 * transition is ready (every pseudo-element's animation exists then), and each frame besides.
 */
const WATCH_VT = () => {
  const w = window as unknown as { __vt: Record<string, { duration: number; easing: string; delay: number; keyframes: Record<string, unknown>[] }> };
  w.__vt = {};
  const read = () => {
    for (const a of document.getAnimations()) {
      const effect = a.effect as KeyframeEffect | null;
      const pseudo = effect?.pseudoElement;
      const name = a instanceof CSSAnimation ? a.animationName : "?";
      // The view transition's own animations, and the arrival's on elements (sky.css `arrive-*`).
      const part = !pseudo && effect?.target instanceof Element ? effect.target.getAttribute("data-arrival-part") : null;
      if (!effect || !((pseudo && pseudo.startsWith("::view-transition")) || (part && name.startsWith("arrive-")))) continue;
      const key = pseudo ? `${pseudo} ${name}` : `[${part}] ${name}`;
      if (w.__vt[key]) continue;
      const t = effect.getTiming();
      w.__vt[key] = { duration: Number(t.duration), easing: String(t.easing), delay: Number(t.delay), keyframes: effect.getKeyframes() as unknown as Record<string, unknown>[] };
    }
  };
  const start = Document.prototype.startViewTransition;
  if (start)
    Document.prototype.startViewTransition = function (this: Document, ...args: Parameters<Document["startViewTransition"]>) {
      // A fresh record for each transition: a glide still running from the trip before can't be read
      // as this one's.
      w.__vt = {};
      const t = start.apply(this, args);
      t.ready.then(
        () => {
          read();
          (window as unknown as { __glideAtReady: string[] }).__glideAtReady = [...((window as unknown as { __glideAtReady?: string[] }).__glideAtReady ?? []), document.documentElement.dataset.arrivalGlide ?? "on"];
        },
        (e: unknown) => ((window as unknown as { __vtError: string }).__vtError = String(e)),
      );
      return t;
    };
  const tick = () => {
    read();
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
};
/** For a failure message: what the transitions saw (the glide mark at `ready`, any error) and the marks now. */
const whyNoGlide = (page: Page) =>
  page.evaluate(() => {
    const w = window as unknown as { __glideAtReady?: string[]; __vtError?: string; __vt: object };
    return JSON.stringify({ atReady: w.__glideAtReady, error: w.__vtError, seen: Object.keys(w.__vt), marks: { ...document.documentElement.dataset } });
  });
/**
 * The bar's glide, once the transition is ready: the composer has the words a moment before that
 * (they are in the commit; the glide's animations start a frame or more later on a loaded machine).
 */
async function glideGroup(page: Page) {
  const name = "::view-transition-group(nebula-bar)";
  await page.waitForFunction((n) => Object.keys((window as unknown as { __vt: object }).__vt).some((k) => k.startsWith(n)), name, { timeout: 5000 }).catch(() => undefined);
  return Object.entries(await vt(page)).find(([k]) => k.startsWith(name))?.[1];
}
const vt = (page: Page) => page.evaluate(() => (window as unknown as { __vt: Record<string, { duration: number; easing: string; delay: number; keyframes: Record<string, unknown>[] }> }).__vt);

test.describe("the glide (the sky moving)", () => {
  // Full Chromium drawing the moving sky: heavier than a page in the headless shell, so these get
  // three times the usual time when the suite runs in parallel.
  test.slow();
  test.use({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  test.beforeEach(async ({ page }) => {
    // Each test is a new context, so a new session: its first arrival is the first.
    await page.addInitScript(() => {
      window.__glintSkyHold = true;
    });
    await page.addInitScript(WATCH_VT);
  });

  test("the bar only translates, over `slow` on `standard`; the old snapshot is hidden, so the live text is what moves", async ({ page }) => {
    await openHome(page);
    await page.waitForFunction(() => window.__glintSky?.state().mode === "live");
    await homeBar(page).focus();
    await page.keyboard.type(FORTY);
    await landedWith(page, FORTY);
    await glideGroup(page);
    const anims = await vt(page);
    const group = Object.entries(anims).find(([k]) => k.startsWith("::view-transition-group(nebula-bar)"));
    expect(group, await whyNoGlide(page)).toBeTruthy();
    const [, g] = group!;
    expect(g.duration).toBe(400);
    // A CSS animation carries its curve on its keyframes.
    expect(g.keyframes[0]!.easing).toBe("cubic-bezier(0.2, 0, 0, 1)");
    // One size at both ends: the text is never scaled.
    const first = g.keyframes[0]!;
    const last = g.keyframes.at(-1)!;
    expect(first.width).toBe(last.width);
    expect(first.height).toBe(last.height);
    expect(first.transform).not.toBe(last.transform);
    // The old snapshot is not faded in or out: it is hidden from the start (sky.css).
    expect(Object.keys(anims).some((k) => k.startsWith("::view-transition-old(nebula-bar)"))).toBe(false);
    expect(Object.keys(anims).some((k) => k.startsWith("::view-transition-new(nebula-bar)"))).toBe(false);
  });

  test("support: the greeting rises 8 px from 120 ms on `base`, the list comes 16 px from the left from 160 ms on `base`; both land with the bar", async ({ page }) => {
    await openHome(page);
    await page.waitForFunction(() => window.__glintSky?.state().mode === "live");
    await homeBar(page).focus();
    await page.keyboard.type("Hello");
    await landedWith(page, "Hello");
    const anims = await vt(page);
    const greeting = anims["[greeting] arrive-rise"];
    expect(greeting, JSON.stringify(Object.keys(anims))).toBeTruthy();
    expect([greeting!.duration, greeting!.delay, greeting!.keyframes[0]!.easing]).toEqual([240, 120, "cubic-bezier(0.05, 0.7, 0.1, 1)"]);
    expect(greeting!.keyframes[0]).toMatchObject({ opacity: "0", translate: "0px 8px" });
    const list = Object.entries(anims).find(([k]) => k.startsWith("::view-transition-new(nebula-chats)"))?.[1];
    expect(list, JSON.stringify(Object.keys(anims))).toBeTruthy();
    expect([list!.duration, list!.delay, list!.keyframes[0]!.easing]).toEqual([240, 160, "cubic-bezier(0.05, 0.7, 0.1, 1)"]);
    // Nothing in support outlasts the lead (the bar's glide, `slow`).
    expect(greeting!.delay + greeting!.duration).toBeLessThanOrEqual(400);
    expect(list!.delay + list!.duration).toBeLessThanOrEqual(400);
    expect(list!.keyframes[0]).toMatchObject({ opacity: "0", translate: "-16px" });
  });

  test("a second arrival in the session glides on `base`", async ({ page }) => {
    await openHome(page);
    await page.waitForFunction(() => window.__glintSky?.state().mode === "live");
    await homeBar(page).focus();
    await page.keyboard.type("first");
    await landedWith(page, "first");
    await page.goto("/?mock=ok");
    await page.waitForLoadState("networkidle");
    await page.waitForFunction(() => window.__glintSky?.state().mode === "live");
    await page.evaluate(() => ((window as unknown as { __vt: object }).__vt = {}));
    await homeBar(page).focus();
    await page.keyboard.press("ControlOrMeta+a");
    await page.keyboard.type("again");
    await landedWith(page, "again");
    const g = await glideGroup(page);
    expect(g?.duration, await whyNoGlide(page)).toBe(240);
  });
});

test.describe("inside Nebula's shell", () => {
  // Full Chromium drawing the moving sky: heavier than a page in the headless shell, so these get
  // three times the usual time when the suite runs in parallel.
  test.slow();
  test.use({ viewport: { width: 1440, height: 900 } });
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      window.__glintSkyHold = true;
    });
    await page.addInitScript(WATCH_VT);
  });

  test("switching chats fades the thread on `fast`, not the page, and not the list", async ({ page }) => {
    await page.goto("/nebula?mock=ok");
    await page.waitForLoadState("networkidle");
    await page.waitForFunction(() => window.__glintSky?.state().mode === "live");
    const rows = page.getByRole("navigation", { name: "Chats" }).locator("[data-chat]");
    await page.evaluate(() => ((window as unknown as { __vt: object }).__vt = {}));
    const id = await rows.nth(1).getAttribute("data-chat");
    await rows.nth(1).click();
    await expect(page).toHaveURL(new RegExp(`/nebula/${id}$`));
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForTimeout(600);
    const names = Object.keys(await vt(page));
    const anims = await vt(page);
    const part = Object.entries(anims).filter(([k]) => /^::view-transition-(old|new)\(/.test(k) && /sky-page-(in|out)/.test(k));
    expect(part.length, JSON.stringify(names)).toBeGreaterThan(0);
    for (const [, a] of part) expect(a.duration).toBe(160);
    // The page's own crossfade runs on the root's group: it must not.
    expect(names.some((k) => /\(root\)/.test(k) && /sky-page/.test(k)), JSON.stringify(names)).toBe(false);
    // The list keeps its place: its snapshots are not faded.
    expect(names.some((k) => /-(old|new)\(nebula-chats\) sky-page/.test(k)), JSON.stringify(names)).toBe(false);
  });
});

// @perf (make perf; excluded from the default run): the arrival's budgets (MOTION.md §11). From the
// first key to the galaxy's end at 1440 × 900, ratio 2: the sky's own work averages under 4 ms a
// frame and never takes 8 while the galaxy runs, and nothing on /nebula shifts. Time it against a
// production build, as e2e/sky-perf.spec.ts says. The numbers are printed and attached.
test.describe("@perf the arrival", () => {
  test.use({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });

  test("@perf the galaxy: sky work under 4 ms a frame on average, never 8, and no layout shift", async ({ page }, testInfo) => {
    test.setTimeout(60_000);
    await page.addInitScript(() => {
      type Shift = { value: number; hadRecentInput: boolean; sources: { node: Node | null }[] };
      const w = window as unknown as { __shifts: { value: number; input: boolean; path: string; nodes: string[] }[] };
      w.__shifts = [];
      new PerformanceObserver((list) => {
        for (const e of list.getEntries() as unknown as Shift[])
          w.__shifts.push({ value: e.value, input: e.hadRecentInput, path: location.pathname, nodes: e.sources.map((x) => (x.node instanceof Element ? x.node.id || x.node.tagName : String(x.node?.nodeName))) });
      }).observe({ type: "layout-shift", buffered: false });
    });
    await openHome(page);
    await page.waitForFunction(() => window.__glintSky?.state().mode === "live");
    await page.waitForTimeout(4500); // the sky faded in, the load grace over
    await page.evaluate(() => {
      (window as unknown as { __shifts: unknown[] }).__shifts = [];
      const w = window as unknown as { __arrival: number[] };
      w.__arrival = [];
      const sky = window.__glintSky!;
      let seen = 0;
      const tick = () => {
        const { frames, lastMs } = sky.stats();
        const phase = sky.arrival().phase;
        // One sample per sky frame drawn while the galaxy runs or settles.
        if (frames !== seen && (phase === "swirl" || phase === "settle")) w.__arrival.push(lastMs);
        seen = frames;
        requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    });
    await homeBar(page).focus();
    await page.keyboard.type("What protects Adobe's margin?");
    await landedWith(page, "What protects Adobe's margin?");
    await expect.poll(() => page.evaluate(() => window.__glintSky!.arrival()), { timeout: 5000 }).toMatchObject({ phase: null, count: 1 });
    const { ms, shifts, state } = await page.evaluate(() => ({
      ms: (window as unknown as { __arrival: number[] }).__arrival,
      shifts: (window as unknown as { __shifts: { value: number; input: boolean; path: string; nodes: string[] }[] }).__shifts,
      state: window.__glintSky!.state(),
    }));
    const round = (v: number) => Math.round(v * 100) / 100;
    const run = { frames: ms.length, skyAvg: round(ms.reduce((a, b) => a + b, 0) / ms.length), skyMax: round(Math.max(...ms)), shifts, quality: state.quality, canvas: state.canvas, dust: state.dust };
    console.log(`arrival perf (this machine): ${JSON.stringify(run)}`);
    await testInfo.attach("arrival-perf.json", { body: JSON.stringify(run, null, 2), contentType: "application/json" });
    expect(run.frames).toBeGreaterThan(40); // the galaxy's `scene` and its settle, at 60 Hz
    expect(run.skyAvg).toBeLessThan(4);
    expect(run.skyMax).toBeLessThan(8);
    expect(run.quality).toBe(0);
    // No layout shift: nothing moves without the person's input (CLS 0). The one entry the browser
    // logs while they type is WT-72's cost line under the composer filling the row kept for it.
    expect(shifts.filter((x) => !x.input)).toEqual([]);
    for (const x of shifts) expect(x.nodes).toEqual(["nebula-composer-status"]);
  });
});

/** The sky's arrival, from its debug handle: the phase and how many have started since the page loaded. */
const arrival = (page: Page) => page.evaluate(() => window.__glintSky!.arrival());

test.describe("the other cases (the sky moving)", () => {
  // Full Chromium drawing the moving sky: heavier than a page in the headless shell, so these get
  // three times the usual time when the suite runs in parallel.
  test.slow();
  test.use({ viewport: { width: 1440, height: 900 } });
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      window.__glintSkyHold = true;
    });
    await page.addInitScript(WATCH_VT);
  });

  test("the first arrival plays the galaxy; a second in the session doesn't", async ({ page }) => {
    await openHome(page);
    await page.waitForFunction(() => window.__glintSky?.state().mode === "live");
    await homeBar(page).focus();
    await page.keyboard.type("first");
    await landedWith(page, "first");
    await expect.poll(() => arrival(page), { timeout: 5000 }).toMatchObject({ count: 1 });
    // It turns for `scene`, lets the dust go, and ends.
    await expect.poll(() => arrival(page), { timeout: 5000 }).toMatchObject({ phase: null, count: 1 });
    await page.goto("/?mock=ok");
    await page.waitForLoadState("networkidle");
    await page.waitForFunction(() => window.__glintSky?.state().mode === "live");
    await homeBar(page).focus();
    await page.keyboard.press("ControlOrMeta+a");
    await page.keyboard.type("again");
    await landedWith(page, "again");
    await page.waitForTimeout(1500);
    expect(await arrival(page)).toMatchObject({ count: 0 });
  });

  test("back from /nebula: the route changes at once, Home has the draft in the bar, and no galaxy", async ({ page }) => {
    // A browser traversal never starts a view transition in this stack (Next restores the route
    // inside the popstate event): no page crossfade and no glide back (docs/decisions/WT-73.md).
    await openHome(page);
    await page.waitForFunction(() => window.__glintSky?.state().mode === "live");
    await homeBar(page).focus();
    await page.keyboard.type(FORTY);
    await landedWith(page, FORTY);
    await page.waitForTimeout(1500);
    await page.evaluate(() => ((window as unknown as { __vt: object }).__vt = {}));
    await page.goBack();
    await expect(page).toHaveURL(/\/\?mock=ok$/);
    await expect(homeBar(page)).toHaveValue(FORTY);
    await page.waitForTimeout(1000);
    expect(Object.keys(await vt(page))).toEqual([]);
    expect(await arrival(page)).toMatchObject({ phase: null, count: 1 }); // the first one only
    // Back on Home, more typing travels again, with the whole draft, and glides on `base`.
    await homeBar(page).focus();
    await homeBar(page).evaluate((el: HTMLTextAreaElement) => el.setSelectionRange(el.value.length, el.value.length));
    await page.keyboard.type("!");
    await landedWith(page, `${FORTY}!`);
    const g = await glideGroup(page);
    expect(g?.duration, await whyNoGlide(page)).toBe(240);
  });

  test("reduced motion: you arrive with your words, no glide, no galaxy, no support motion", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await openHome(page);
    await homeBar(page).focus();
    await page.keyboard.type(FORTY);
    await landedWith(page, FORTY);
    await page.waitForTimeout(1000);
    expect(Object.keys(await vt(page)).filter((k) => /nebula-bar|nebula-chats|arrive-/.test(k))).toEqual([]);
    expect(await arrival(page)).toMatchObject({ phase: null, count: 0 });
  });

  test("no view-transition support: the route changes at once, and the dust still turns", async ({ page }) => {
    await page.addInitScript(() => {
      delete (Document.prototype as unknown as { startViewTransition?: unknown }).startViewTransition;
    });
    await openHome(page);
    await page.waitForFunction(() => window.__glintSky?.state().mode === "live");
    await homeBar(page).focus();
    await page.keyboard.type(FORTY);
    await landedWith(page, FORTY);
    expect(Object.keys(await vt(page)).filter((k) => /view-transition/.test(k))).toEqual([]);
    await expect.poll(() => arrival(page), { timeout: 5000 }).toMatchObject({ count: 1 });
  });
});

// Phones (pointer: coarse) travel on send, not on the first key: a route change under a phone's
// keyboard can drop it, and there was no real phone to try the handover on (docs/decisions/WT-73.md).
test.describe("phones", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

  test("typing stays on Home; Enter carries the words, focused, caret at the end; nothing is sent", async ({ page }) => {
    const writes = watchWrites(page);
    await openHome(page);
    await homeBar(page).focus();
    await page.keyboard.type("What protects Adobe's margin?");
    await page.waitForTimeout(500);
    await expect(page).toHaveURL(/\/\?mock=ok$/);
    await expect(homeBar(page)).toHaveValue("What protects Adobe's margin?");
    await page.keyboard.press("Enter");
    await landedWith(page, "What protects Adobe's margin?");
    await page.waitForLoadState("networkidle");
    expect(writes).toEqual([]);
  });

  test("the send button carries the words too, and both bars are the composer's width", async ({ page }) => {
    const writes = watchWrites(page);
    await openHome(page);
    expect((await page.locator("form:has(#ask)").boundingBox())!.width).toBe(358);
    await homeBar(page).tap();
    await page.keyboard.type("Pitch Adobe long");
    await page.locator("form:has(#ask)").getByRole("button", { name: "Ask Nebula: send" }).tap();
    await landedWith(page, "Pitch Adobe long");
    expect((await page.locator("form:has(#nebula-composer)").boundingBox())!.width).toBe(358);
    await page.waitForLoadState("networkidle");
    expect(writes).toEqual([]);
  });

  test("a chip travels at once, as on a desktop", async ({ page }) => {
    await openHome(page);
    await page.getByRole("list", { name: "Examples" }).first().getByRole("button", { name: "Should the fund buy Adobe?" }).tap();
    await landedWith(page, "Should the fund buy Adobe?");
  });
});

// The review's cases (docs/decisions/WT-73.md, "review fixes").
test.describe("trips that don't go to plan", () => {
  test.use({ viewport: { width: 1440, height: 900 } });
  test.slow();
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      window.__glintSkyHold = true;
    });
    await page.addInitScript(WATCH_VT);
  });

  test("a trip overtaken by another link leaves nothing behind, and Home travels again after", async ({ page }) => {
    await openHome(page);
    await homeBar(page).focus();
    // The key and the top bar's link in one task: the router drops the trip's navigation for the
    // later one, so /nebula never commits, whatever the network and the prefetch cache do.
    const marked = await page.evaluate(() => {
      document.execCommand("insertText", false, "W");
      const at = document.documentElement.dataset.arrival ?? null;
      document.querySelector<HTMLAnchorElement>("header a[href='/screener']")!.click();
      return at;
    });
    expect(marked).toBe("first");
    await expect(page).toHaveURL(/\/screener/);
    await page.waitForTimeout(1500);
    await expect(page).toHaveURL(/\/screener/);
    expect(await page.evaluate(() => ({ ...document.documentElement.dataset }))).not.toHaveProperty("arrival");
    // Nebula by its own link: no galaxy, no glide; the composer has the draft, as any visit does.
    await page.evaluate(() => ((window as unknown as { __vt: object }).__vt = {}));
    await page.getByRole("banner").getByRole("link", { name: "Ask Nebula" }).click();
    await expect(page).toHaveURL(/\/nebula$/);
    await page.waitForTimeout(1000);
    expect(await page.evaluate(() => window.__glintSky!.arrival())).toMatchObject({ count: 0 });
    expect(Object.keys(await vt(page)).filter((k) => /nebula-bar/.test(k))).toEqual([]);
    // Home again, by the wordmark (a reload would start the draft empty): its bar travels.
    await page.getByRole("banner").getByRole("link").first().click();
    await expect(page).toHaveURL(/\/(\?mock=ok)?$/);
    await expect(homeBar(page)).toHaveValue("W");
    await homeBar(page).focus();
    await homeBar(page).evaluate((el: HTMLTextAreaElement) => el.setSelectionRange(el.value.length, el.value.length));
    await page.keyboard.type("hat");
    await landedWith(page, "What");
  });

  test("Back as soon as you arrive, then typing again: the second trip keeps its own timing", async ({ page }) => {
    await openHome(page);
    await page.waitForFunction(() => window.__glintSky?.state().mode === "live");
    await homeBar(page).focus();
    await page.keyboard.type("first");
    await landedWith(page, "first");
    await page.goBack(); // well inside the first trip's 780 ms of marks
    await expect(page).toHaveURL(/\/\?mock=ok$/);
    await page.evaluate(() => ((window as unknown as { __vt: object }).__vt = {}));
    await homeBar(page).focus();
    await homeBar(page).evaluate((el: HTMLTextAreaElement) => el.setSelectionRange(el.value.length, el.value.length));
    await page.keyboard.type("!");
    await landedWith(page, "first!");
    const g = await glideGroup(page);
    expect(g?.duration, await whyNoGlide(page)).toBe(240);
  });

  test("a chip in Home's other bar during a trip changes nothing: the typed words arrive", async ({ page }) => {
    await openHome(page);
    await homeBar(page).focus();
    await page.keyboard.type("Hello");
    await page.getByRole("list", { name: "Examples" }).nth(1).getByRole("button", { name: "Pitch Adobe long, ten slides" }).click({ timeout: 1000 }).catch(() => undefined);
    await landedWith(page, "Hello");
  });
});

test.describe("two widths", () => {
  // Between 640 and 792 px the two pages' side paddings differ: the bar is in its place at once.
  test.use({ viewport: { width: 700, height: 900 } });
  test.slow();
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      window.__glintSkyHold = true;
    });
    await page.addInitScript(WATCH_VT);
  });

  test("when Home's bar and the composer differ in width, nothing glides and the words arrive", async ({ page }) => {
    await openHome(page);
    await page.waitForFunction(() => window.__glintSky?.state().mode === "live");
    const home = (await page.locator("form:has(#ask)").boundingBox())!.width;
    await homeBar(page).focus();
    await page.keyboard.type(FORTY);
    await landedWith(page, FORTY);
    const composerWidth = (await page.locator("form:has(#nebula-composer)").boundingBox())!.width;
    expect(composerWidth).not.toBe(home);
    // A group with `animation: none` runs no animation at all.
    expect(Object.keys(await vt(page)).filter((k) => k.startsWith("::view-transition-group(nebula-bar)"))).toEqual([]);
  });
});
