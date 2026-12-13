import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { THEME_COLOR } from "@/lib/prefs";
import { COLOR_TOKENS, THEMES, type Theme } from "@/lib/tokens";

// The colour tokens in app/tokens.css for both themes, checked as the browser will render them:
// OKLCH → sRGB, alpha tokens composited over each surface, WCAG 2.x contrast. The tables in
// docs/DESIGN.md must stay true of these numbers.

const css = readFileSync(path.resolve(__dirname, "../app/tokens.css"), "utf8");

type Block = Theme | "paper";
const SELECTOR: Record<Block, string> = { night: ':root,\n[data-theme="night"] {', assay: '[data-theme="assay"] {', paper: '[data-theme="paper"] {' };

function block(theme: Block): string {
  const start = css.indexOf(SELECTOR[theme]);
  if (start < 0) throw new Error(`no block for ${theme}`);
  return css.slice(start, css.indexOf("\n}", start));
}

type Lin = [number, number, number];
type Token = { L: number; C: number; H: number; alpha: number };

function token(theme: Block, name: string): Token {
  const m = new RegExp(`--${name}:\\s*oklch\\(([\\d.]+)%\\s+([\\d.]+)\\s+([\\d.]+)(?:\\s*/\\s*([\\d.]+))?\\)`).exec(block(theme));
  if (!m) throw new Error(`--${name} is not an oklch() token in ${theme}`);
  return { L: Number(m[1]) / 100, C: Number(m[2]), H: Number(m[3]), alpha: m[4] === undefined ? 1 : Number(m[4]) };
}

function toLinear({ L, C, H }: Token): Lin {
  const a = C * Math.cos((H * Math.PI) / 180);
  const b = C * Math.sin((H * Math.PI) / 180);
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  const clamp = (x: number) => Math.min(1, Math.max(0, x));
  return [
    clamp(4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s),
    clamp(-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s),
    clamp(-0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s),
  ];
}

// Alpha compositing happens on gamma-encoded sRGB in browsers.
const enc = (c: number) => (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055);
const dec = (c: number) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
function over(fg: Token, bg: Lin): Lin {
  const f = toLinear(fg);
  return f.map((c, i) => dec(enc(c) * fg.alpha + enc(bg[i] as number) * (1 - fg.alpha))) as Lin;
}
const lum = (c: Lin) => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
const contrast = (a: Lin, b: Lin) => (Math.max(lum(a), lum(b)) + 0.05) / (Math.min(lum(a), lum(b)) + 0.05);
const ratio = (theme: Block, fg: string, bg: string) => contrast(over(token(theme, fg), toLinear(token(theme, bg))), toLinear(token(theme, bg)));

const SURFACES = ["ground", "paper", "dune"];
const TEXT = ["ink", "ink-soft", "muted", "brand", "brand-soft", "hand-ink", "pos", "neg", "caution"];
const NON_TEXT = ["line-strong", "nodata", "chart-b", "agent-analyst", "agent-risk", "agent-pm"];

describe.each(THEMES)("%s theme", (theme) => {
  it("defines every colour token as oklch()", () => {
    for (const name of COLOR_TOKENS) expect(() => token(theme, name), name).not.toThrow();
  });

  it.each(TEXT)("text token %s is ≥ 4.5:1 on ground, paper and dune", (name) => {
    for (const s of SURFACES) expect(ratio(theme, name, s), `${name} on ${s}`).toBeGreaterThanOrEqual(4.5);
  });

  it.each(NON_TEXT)("non-text token %s is ≥ 3:1 on ground, paper and dune", (name) => {
    for (const s of SURFACES) expect(ratio(theme, name, s), `${name} on ${s}`).toBeGreaterThanOrEqual(3);
  });

  it("the hand (focus ring, handles) is ≥ 3:1 on ground and paper", () => {
    for (const s of ["ground", "paper"]) expect(ratio(theme, "hand", s), s).toBeGreaterThanOrEqual(3);
  });

  it("text on the band, on brand fills, on the banner and on the caution wash is ≥ 4.5:1", () => {
    expect(ratio(theme, "band-ink", "band")).toBeGreaterThanOrEqual(4.5);
    expect(ratio(theme, "band-soft", "band")).toBeGreaterThanOrEqual(4.5);
    expect(ratio(theme, "on-brand", "brand")).toBeGreaterThanOrEqual(4.5);
    expect(ratio(theme, "on-banner", "banner")).toBeGreaterThanOrEqual(4.5);
    expect(ratio(theme, "caution", "caution-wash")).toBeGreaterThanOrEqual(4.5);
  });

  it("a primary button's label stays ≥ 4.5:1 on its hover fill (brand-soft)", () => {
    expect(ratio(theme, "on-brand", "brand-soft")).toBeGreaterThanOrEqual(4.5);
  });

  it("text stays ≥ 4.5:1 on the washes the UI uses: hand/10, brand/10 and row-hover", () => {
    const paper = toLinear(token(theme, "paper"));
    const wash = (name: string, a: number) => over({ ...token(theme, name), alpha: a }, paper);
    // row-hover is color-mix(in oklab, dune 50%, paper); dune and paper share a hue to within a
    // degree, so that midpoint is the midpoint in L, C and H.
    const d = token(theme, "dune");
    const p = token(theme, "paper");
    const rowHover = toLinear({ L: (d.L + p.L) / 2, C: (d.C + p.C) / 2, H: (d.H + p.H) / 2, alpha: 1 });
    const on = (fg: string, bg: Lin) => contrast(over(token(theme, fg), bg), bg);
    for (const fg of ["hand-ink", "ink-soft", "ink"]) expect(on(fg, wash("hand", 0.1)), `${fg} on hand/10`).toBeGreaterThanOrEqual(4.5);
    expect(on("brand", wash("brand", 0.1)), "brand on brand/10").toBeGreaterThanOrEqual(4.5);
    for (const fg of ["muted", "ink-soft", "brand"]) expect(on(fg, rowHover), `${fg} on row-hover`).toBeGreaterThanOrEqual(4.5);
  });

  it("up is blue and down is red (DUNE.md §3), so direction reads without the accent", () => {
    const up = token(theme, "pos").H;
    const down = token(theme, "neg").H;
    expect(up).toBeGreaterThanOrEqual(220);
    expect(up).toBeLessThanOrEqual(270);
    expect(down).toBeLessThanOrEqual(40);
  });

  it("up and down differ in hue by at least 120°, so they never read as one colour", () => {
    const d = Math.abs(token(theme, "pos").H - token(theme, "neg").H);
    expect(Math.min(d, 360 - d)).toBeGreaterThanOrEqual(120);
  });

  it("borders are alpha over ink, so they blend into every surface", () => {
    const ink = token(theme, "ink");
    for (const n of ["line", "line-strong"]) {
      const t = token(theme, n);
      expect(t.alpha, n).toBeLessThan(1);
      expect([t.L, t.C, t.H]).toEqual([ink.L, ink.C, ink.H]);
    }
  });

  it("text is ≥ 4.5:1 on the well and on raised surfaces too (chart beds, lifted panels)", () => {
    for (const s of ["well", "raised"]) for (const name of ["ink", "ink-soft", "muted", "brand"]) expect(ratio(theme, name, s), `${name} on ${s}`).toBeGreaterThanOrEqual(4.5);
  });

  it("surfaces step in one direction: ground, paper, dune", () => {
    const [g, p, d] = SURFACES.map((s) => token(theme, s).L) as [number, number, number];
    if (theme === "night") expect(g < p && p < d).toBe(true);
    else expect(p > g && g > d).toBe(true);
  });
});

it("Dune's depth: the well sits below the ground, and raised above dune", () => {
  expect(token("night", "well").L).toBeLessThan(token("night", "ground").L);
  expect(token("night", "raised").L).toBeGreaterThan(token("night", "dune").L);
});

it("the accent is copper and never a direction or warning colour", () => {
  const b = token("night", "brand");
  expect(b.H).toBeGreaterThanOrEqual(45);
  expect(b.H).toBeLessThanOrEqual(75);
  for (const status of ["pos", "neg", "caution"]) {
    const d = Math.abs(b.H - token("night", status).H);
    expect(Math.min(d, 360 - d), `brand vs ${status}`).toBeGreaterThanOrEqual(25);
  }
});

const hex = (t: Token) =>
  toLinear(t)
    .map((c) => Math.round(enc(c) * 255).toString(16).padStart(2, "0"))
    .join("")
    .toUpperCase();

it("Night is DUNE.md §3 exactly", () => {
  const dune: Record<string, string> = {
    ground: "110E0B",
    paper: "1B1611",
    raised: "251E17",
    well: "0A0806",
    ink: "EDE3CF",
    "ink-soft": "C4B8A2",
    muted: "978B79",
    brand: "C98A52",
    "brand-soft": "D8B48A",
    hand: "F0C987",
    "on-brand": "1B1611",
    pos: "7FB6EE",
    neg: "E5605A",
  };
  for (const [name, want] of Object.entries(dune)) expect(hex(token("night", name)), name).toBe(want);
});

it("Night is darker than Assay on every surface", () => {
  for (const s of SURFACES) expect(token("night", s).L).toBeLessThan(token("assay", s).L);
});

it("Assay keeps the user's three anchors exact", () => {
  expect(hex(token("assay", "brand"))).toBe("1F3D2B");
  expect(hex(token("assay", "ground"))).toBe("E8DCC4");
  expect(hex(token("assay", "hand"))).toBe("8B5CF6");
});

describe("paper, the pitch slide (DUNE.md §3)", () => {
  const PAPER_TEXT = ["ink", "ink-soft", "muted", "brand", "hand-ink", "pos", "neg", "caution"];
  const PAPER_NON_TEXT = ["line-strong", "nodata", "chart-b", "hand"];

  it("defines every colour token as oklch()", () => {
    for (const name of COLOR_TOKENS) expect(() => token("paper", name), name).not.toThrow();
  });

  it("is the paper row exactly: sand ground, dark ink, bronze, copper", () => {
    expect(hex(token("paper", "paper"))).toBe("EDE3CF");
    expect(hex(token("paper", "ink"))).toBe("1C1611");
    expect(hex(token("paper", "brand"))).toBe("7A4E2A");
    expect(hex(token("paper", "brand-soft"))).toBe("C98A52");
  });

  it.each(PAPER_TEXT)("text token %s is ≥ 4.5:1 on ground, paper and dune", (name) => {
    for (const s of SURFACES) expect(ratio("paper", name, s), `${name} on ${s}`).toBeGreaterThanOrEqual(4.5);
  });

  it.each(PAPER_NON_TEXT)("non-text token %s is ≥ 3:1 on ground, paper and dune", (name) => {
    for (const s of SURFACES) expect(ratio("paper", name, s), `${name} on ${s}`).toBeGreaterThanOrEqual(3);
  });

  it("text on bronze fills and on the banner is ≥ 4.5:1; copper is too light to be text", () => {
    expect(ratio("paper", "on-brand", "brand")).toBeGreaterThanOrEqual(4.5);
    expect(ratio("paper", "on-banner", "banner")).toBeGreaterThanOrEqual(4.5);
    expect(ratio("paper", "caution", "caution-wash")).toBeGreaterThanOrEqual(4.5);
    expect(ratio("paper", "brand-soft", "paper")).toBeLessThan(3);
  });

  it("borders are alpha over ink; up is blue and down is red", () => {
    const ink = token("paper", "ink");
    for (const n of ["line", "line-strong"]) expect([token("paper", n).L, token("paper", n).C, token("paper", n).H]).toEqual([ink.L, ink.C, ink.H]);
    expect(token("paper", "pos").H).toBeGreaterThanOrEqual(220);
    expect(token("paper", "neg").H).toBeLessThanOrEqual(40);
  });
});

it("the phone's status bar colour is each theme's ground (lib/prefs THEME_COLOR, WT-74)", () => {
  for (const theme of THEMES) expect(THEME_COLOR[theme], theme).toBe(`#${hex(token(theme, "ground"))}`);
});
