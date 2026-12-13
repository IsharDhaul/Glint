import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { SKY_SCRIPT } from "@/components/sky/script";
import { MOTION_KEY, PREFS_SCRIPT } from "@/lib/prefs";
import { REVEAL, revealPlan, revealProgress, revealStyle } from "@/lib/motion/reveal";

const WEB = path.resolve(__dirname, "../../..");
const SKY_CSS = readFileSync(path.join(WEB, "src/components/sky/sky.css"), "utf8");
const GLOBALS_CSS = readFileSync(path.join(WEB, "src/app/globals.css"), "utf8");

describe("<Reveal>: rise on enter, scrubbed (MOTION.md §5)", () => {
  it("rises 22 px and fades in over the last 30% of the window's height", () => {
    expect(REVEAL).toMatchObject({ rise: 22, zone: 0.3 });
    expect(revealPlan(3000, 900, 9000)).toEqual({ mode: "scrub", reach: 270 });
    expect(revealStyle(0)).toEqual({ opacity: 0, y: 22 });
    expect(revealStyle(0.5)).toEqual({ opacity: 0.5, y: 11 });
    expect(revealStyle(1)).toEqual({ opacity: 1, y: 0 });
  });

  it("is linear in scroll, from its top entering the window to 30% of the way up", () => {
    const top = 3000;
    const at = (scroll: number) => revealProgress(top, 270, scroll, 900);
    expect(at(2000)).toBe(0); // still below the window
    expect(at(2100)).toBe(0); // its top is at the window's bottom edge
    expect(at(2235)).toBe(0.5);
    expect(at(2370)).toBe(1);
    expect(at(5000)).toBe(1);
  });

  it("scrolling back reverses it: nothing plays once and stays", () => {
    const at = (scroll: number) => revealProgress(3000, 270, scroll, 900);
    const down = [2150, 2250, 2350].map(at);
    const up = [2350, 2250, 2150].map(at).reverse();
    expect(up).toEqual(down);
    expect(at(2370)).toBe(1);
    expect(at(2100)).toBe(0); // scrolled back above it: hidden again
  });

  it("content in the first window at the top of the page never waits", () => {
    expect(revealPlan(0, 900, 9000).mode).toBe("rest");
    expect(revealPlan(899, 900, 9000).mode).toBe("rest");
    expect(revealPlan(900, 900, 9000).mode).toBe("scrub");
  });

  it("the last card on a page reaches full opacity at the bottom of the page", () => {
    // Its top is 150 px above the end of the page: it can only ever rise 150 px into the window.
    const pageH = 9000;
    const top = pageH - 150;
    const plan = revealPlan(top, 900, pageH);
    expect(plan).toEqual({ mode: "scrub", reach: 149 }); // what is left, less a pixel for fractional boxes
    const bottom = pageH - 900; // the furthest the page scrolls
    expect(revealProgress(top, plan.reach, bottom, 900)).toBe(1);
    expect(revealProgress(top, plan.reach, bottom - 0.4, 900)).toBe(1); // a scroll limit a fraction short still gets there
    expect(revealProgress(top, plan.reach, bottom - 75, 900)).toBeCloseTo(0.5, 1);
    // With the full 270 px it would have stopped short: that is the bug this guards.
    expect(revealProgress(top, 270, bottom, 900)).toBeLessThan(1);
  });

  it("a stretch too short to scrub just shows", () => {
    expect(revealPlan(8990, 900, 9000)).toEqual({ mode: "rest", reach: 0 });
    expect(revealProgress(8990, 0, 0, 900)).toBe(1);
  });
});

describe("the stylesheet agrees with the code", () => {
  it("the CSS path rises by the same 22 px, inside @supports, with the end state as the default", () => {
    expect(SKY_CSS).toContain(`translate: 0 ${REVEAL.rise}px;`);
    const supports = SKY_CSS.slice(SKY_CSS.indexOf("@supports (animation-timeline: view())"));
    expect(supports).toContain('.reveal[data-reveal="scrub"]');
    // A zero inset, so the page's scroll-padding never shortens the stretch the engine planned (WT-74).
    expect(supports).toContain("animation-timeline: view(block 0px);");
    expect(supports).toContain("cover var(--reveal-reach, 30vh)");
    // Outside @supports there is no rule that hides a .reveal: unstyled, it is simply shown.
    expect(SKY_CSS.slice(0, SKY_CSS.indexOf("@supports (animation-timeline: view())"))).not.toMatch(/\.reveal[^{]*\{[^}]*opacity:\s*0/);
  });

  it("writes no duration or curve by hand: route changes use the motion tokens", () => {
    expect(SKY_CSS).toContain("var(--dur-base) var(--ease-exit)");
    expect(SKY_CSS).toContain("var(--dur-base) var(--ease-enter)");
    expect(SKY_CSS).not.toMatch(/\b\d+m?s\b(?!\w)/); // no literal time such as 240ms or 0.3s
    expect(SKY_CSS).not.toContain("cubic-bezier");
  });

  it("the sky is decoration: no pointer events, hidden in print, and absent without a script", () => {
    expect(SKY_CSS).toMatch(/\.sky \{[^}]*pointer-events: none;/);
    expect(SKY_CSS).toMatch(/html:not\(\[data-sky\]\) \.sky \{\s*display: none;/);
    expect(SKY_CSS).toMatch(/@media print \{\s*\.sky \{\s*display: none;/);
  });

  it("photos screen onto a ground in their own stacking context (the brief's gotcha)", () => {
    expect(SKY_CSS).toMatch(/\.sky \{[^}]*isolation: isolate;[^}]*background: var\(--ground\);/);
    expect(SKY_CSS).toMatch(/\.sky-layer \{[^}]*mix-blend-mode: screen;/);
    expect(SKY_CSS).toMatch(/html\[data-sky="live"\] \.sky-view \{\s*background: var\(--ground\);/);
  });

  it("a band's side edges are feathered, so its lean never shows a hard edge", () => {
    const band = SKY_CSS.slice(SKY_CSS.indexOf('.sky-layer[data-side="top"],'), SKY_CSS.indexOf("@media print"));
    expect(band).toContain("to right in oklab, transparent, #000 7%, #000 93%, transparent");
    expect(band).toContain("mask-composite: intersect;");
    // The top band keeps WT-57's vertical fade and crop, so it matches the still photo it replaces.
    expect(band).toContain("transparent, #000 16%, #000 48%, transparent");
    expect(band).toContain("object-position: 50% 35%;");
    expect(GLOBALS_CSS).toContain("mask-image: linear-gradient(in oklab, transparent, #000 16%, #000 48%, transparent);");
    expect(GLOBALS_CSS).toContain("object-position: 50% 35%;");
  });

  it("the Settings toggle stills what the system setting stills", () => {
    // globals.css has the rule under the media query; sky.css repeats it for data-motion="reduce".
    for (const decl of ["animation: none !important;", "transition: none !important;", "scroll-behavior: auto !important;"]) {
      expect(GLOBALS_CSS.slice(GLOBALS_CSS.indexOf("@media (prefers-reduced-motion: reduce)"))).toContain(decl);
      expect(SKY_CSS.slice(SKY_CSS.indexOf('html[data-motion="reduce"] *'))).toContain(decl);
    }
    expect(SKY_CSS).toContain('html[data-motion="reduce"]::view-transition-group(*)');
    expect(SKY_CSS).toMatch(/@media \(prefers-reduced-motion: reduce\) \{\s*::view-transition-group\(\*\)/);
  });
});

/** Run the two head scripts as the browser would, against a stand-in document. */
function boot(stored: Record<string, string>, opts: { systemReduce?: boolean; throws?: boolean; noMatchMedia?: boolean } = {}) {
  const dataset: Record<string, string> = { theme: "night", density: "compact" };
  const localStorage = {
    getItem: (k: string) => {
      if (opts.throws) throw new Error("SecurityError");
      return stored[k] ?? null;
    },
  };
  const matchMedia = opts.noMatchMedia ? undefined : (q: string) => ({ matches: q.includes("reduce") && Boolean(opts.systemReduce) });
  const doc = { documentElement: { dataset } };
  new Function("document", "localStorage", PREFS_SCRIPT)(doc, localStorage);
  new Function("document", "matchMedia", SKY_SCRIPT)(doc, matchMedia);
  return dataset;
}

describe("before first paint", () => {
  it("the stored Reduce motion choice sets data-motion, and the sky starts still", () => {
    expect(boot({ [MOTION_KEY]: "reduce" })).toMatchObject({ motion: "reduce", sky: "still" });
  });

  it("with nothing stored the system setting decides", () => {
    expect(boot({})).toEqual({ theme: "night", density: "compact", sky: "live" });
    expect(boot({}, { systemReduce: true })).toMatchObject({ sky: "still" });
    expect(boot({}, { systemReduce: true })).not.toHaveProperty("motion");
  });

  it("ignores anything but the one stored value", () => {
    expect(boot({ [MOTION_KEY]: "yes" })).not.toHaveProperty("motion");
    expect(boot({ [MOTION_KEY]: "" })).toMatchObject({ sky: "live" });
  });

  it("survives blocked storage and a browser with no matchMedia: the sky still runs", () => {
    expect(boot({}, { throws: true })).toMatchObject({ theme: "night", sky: "live" });
    expect(boot({}, { noMatchMedia: true })).toMatchObject({ sky: "live" });
  });

  it("the sky's script never touches storage itself", () => {
    expect(SKY_SCRIPT).not.toContain("localStorage");
    expect(MOTION_KEY).toBe("glint.motion");
  });
});
