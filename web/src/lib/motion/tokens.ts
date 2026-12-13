// Motion tokens (docs/design/MOTION.md §2). The one place a duration, curve or spring is written
// down: Motion reads the objects here, and CSS reads the same values as custom properties
// (MOTION_CSS, rendered once into the document by the sky's mount). Changing a value here is a
// change to MOTION.md §2 and needs the same sign-off.

/** Durations in milliseconds. */
export const DURATION = {
  /** press, toggle */
  instant: 80,
  /** hover colour, focus ring */
  fast: 160,
  /** enter, exit, route crossfade */
  base: 240,
  /** panel, sheet, plan step tick */
  slow: 400,
  /** first-load reveal of the hero */
  scene: 700,
  /** sky fade-in; the floor for anything ambient */
  ambient: 2400,
} as const;

export type DurationToken = keyof typeof DURATION;

/** The ambient timings MOTION.md §2 names beside `ambient`, in milliseconds. */
export const AMBIENT = {
  skyFadeIn: 2400,
  twinkleMin: 6000,
  twinkleMax: 18000,
  constellationDraw: 3200,
  /** the hero's words arrive this far apart */
  sceneWordGap: 160,
} as const;

export type Bezier = readonly [number, number, number, number];

/** Curves: for anything the app drives. Anything scrubbed by scroll is linear. */
export const CURVE = {
  /** moves within the screen */
  standard: [0.2, 0, 0, 1],
  /** arriving (decelerate) */
  enter: [0.05, 0.7, 0.1, 1],
  /** leaving (accelerate) */
  exit: [0.3, 0, 0.8, 0.15],
} as const satisfies Record<string, Bezier>;

export type CurveToken = keyof typeof CURVE;

export interface SpringToken {
  readonly stiffness: number;
  readonly damping: number;
  readonly mass: number;
}

/** Springs: for anything a hand drives. Motion's `stiffness / damping / mass`. */
export const SPRING = {
  /** slow, no overshoot: the sky leaning to the cursor */
  follow: { stiffness: 60, damping: 20, mass: 1 },
  /** tight: smoothing scroll progress */
  scroll: { stiffness: 120, damping: 30, mass: 1 },
  /** quick, about 3% overshoot: exhibit growth, button hover */
  lift: { stiffness: 260, damping: 24, mass: 1 },
  /** soft: exhibit tilt and spotlight */
  tilt: { stiffness: 180, damping: 22, mass: 1 },
  /** visible settle: release on pointer leave */
  settle: { stiffness: 140, damping: 18, mass: 1 },
  /** quick, critically damped (response 0.3 s): a sheet or drawer opening, closing, and let go after a drag */
  sheet: { stiffness: 440, damping: 42, mass: 1 },
} as const satisfies Record<string, SpringToken>;

export type SpringName = keyof typeof SPRING;

/** Seconds, for Motion's `duration`. */
export const seconds = (token: DurationToken): number => DURATION[token] / 1000;

const bezierCss = (b: Bezier): string => `cubic-bezier(${b.join(", ")})`;

/** The durations and curves as CSS custom properties: `--dur-base`, `--ease-enter`, … */
export const MOTION_VARS: Readonly<Record<string, string>> = {
  ...Object.fromEntries(Object.entries(DURATION).map(([name, ms]) => [`--dur-${name}`, `${ms}ms`])),
  ...Object.fromEntries(Object.entries(CURVE).map(([name, b]) => [`--ease-${name}`, bezierCss(b)])),
  "--dur-constellation": `${AMBIENT.constellationDraw}ms`,
};

/** One `:root` rule carrying MOTION_VARS, so CSS and Motion read the same numbers. */
export const MOTION_CSS = `:root{${Object.entries(MOTION_VARS)
  .map(([k, v]) => `${k}:${v}`)
  .join(";")}}`;
