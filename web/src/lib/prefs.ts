// Display preferences are attributes on <html>, persisted per browser in localStorage: density,
// theme and reduced motion (data-motion="reduce", docs/design/MOTION.md §12). Night is the default theme, Assay the other (PLAN.md D11; `Theme` in
// contracts/enums.py). The settings API (WT-12's /api/me/settings) can take over storage later.

import { THEMES, type Theme } from "@/lib/tokens";

export type Density = "compact" | "comfortable";

export const DENSITY_KEY = "glint.density";
export const THEME_KEY = "glint.theme";
/** "reduce" while the Settings toggle is on; absent otherwise, and the system setting decides. */
export const MOTION_KEY = "glint.motion";

/** A value as a JS literal that is safe inside an inline <script>: JSON.stringify, then `<`, `>`,
 * `/`, U+2028 and U+2029 as \u escapes, so no value can close the tag or break the line. */
export function scriptLiteral(value: unknown): string {
  return JSON.stringify(value).replace(
    /[<>/\u2028\u2029]/g,
    (c) => `\\u${c.charCodeAt(0).toString(16).padStart(4, "0")}`,
  );
}

/** Each theme's ground (tokens.css `--ground`, in hex): a phone paints its status bar and browser
 * chrome in it, through `<meta name="theme-color">` (WT-74). tokens.test.ts checks they match. */
export const THEME_COLOR: Record<(typeof THEMES)[number], string> = { night: "#110E0B", assay: "#E8DCC4" };

/** Runs in <head> before first paint so no stored preference flashes. It also adds the
 * theme-color meta, in the stored theme's ground, so the status bar matches from the first frame;
 * it is added here rather than rendered, so hydration never sees it change. */
export const PREFS_SCRIPT = `(function(){var d=document.documentElement;try{var n=localStorage.getItem(${scriptLiteral(DENSITY_KEY)});if(n==="compact"||n==="comfortable")d.dataset.density=n;var t=localStorage.getItem(${scriptLiteral(THEME_KEY)});if(${scriptLiteral(THEMES)}.indexOf(t)>=0)d.dataset.theme=t;if(localStorage.getItem(${scriptLiteral(MOTION_KEY)})==="reduce")d.dataset.motion="reduce"}catch(e){}try{var m=document.createElement("meta");m.name="theme-color";m.content=${scriptLiteral(THEME_COLOR)}[d.dataset.theme]||${scriptLiteral(THEME_COLOR.night)};document.head.appendChild(m)}catch(e){}})();`;

export function applyPref(attr: "density" | "theme", value: string, key: string): void {
  document.documentElement.dataset[attr] = value;
  try {
    localStorage.setItem(key, value);
  } catch {
    // Storage blocked (private mode): the choice lasts for this page only.
  }
}

export function applyTheme(theme: Theme): void {
  applyPref("theme", theme, THEME_KEY);
  const color = (THEME_COLOR as Partial<Record<Theme, string>>)[theme];
  if (color) document.querySelector('meta[name="theme-color"]')?.setAttribute("content", color);
}

/** The "Reduce motion" toggle (MOTION.md §12): on stores the choice; off returns to the system setting. */
export function applyReduceMotion(reduce: boolean): void {
  if (reduce) document.documentElement.dataset.motion = "reduce";
  else delete document.documentElement.dataset.motion;
  try {
    if (reduce) localStorage.setItem(MOTION_KEY, "reduce");
    else localStorage.removeItem(MOTION_KEY);
  } catch {
    // Storage blocked (private mode): the choice lasts for this page only.
  }
}
