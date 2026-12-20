// The draft (WT-73, docs/design/MOTION.md §9a): the words in Home's bar and in Nebula's composer,
// and where the caret is, kept outside React so both bars read the same thing. Typing in Home's
// bar writes here and travels to /nebula; the composer mounts with what is here, so a keystroke
// made while the page changes lands in the draft and is never lost. Nothing here sends anything.

import { useCallback, useLayoutEffect, useState } from "react";

export interface Draft {
  text: string;
  /** The caret, or the selection: offsets into `text`. */
  start: number;
  end: number;
}

/** The id of the composer's text box on /nebula: where the words land, and what "Ask Nebula" focuses. */
export const COMPOSER_ID = "nebula-composer";

const EMPTY: Draft = Object.freeze({ text: "", start: 0, end: 0 });

let current: Draft = EMPTY;
const listeners = new Set<() => void>();

const clampTo = (n: number, text: string): number => Math.max(0, Math.min(text.length, Math.round(n)));

export const draft = {
  get: (): Draft => current,
  /** Set the words; the caret defaults to their end. Listeners hear only a change. */
  set(text: string, start: number = text.length, end: number = start): void {
    const next = { text, start: clampTo(start, text), end: clampTo(Math.max(start, end), text) };
    if (next.text === current.text && next.start === current.start && next.end === current.end) return;
    current = next;
    for (const cb of listeners) cb();
  },
  /**
   * Set the words and the caret without telling any listener, so no React state changes: for keys
   * pressed on Home while a trip is under way (AskBar). The composer reads the draft when it mounts.
   */
  write(text: string, start: number = text.length, end: number = start): void {
    current = { text, start: clampTo(start, text), end: clampTo(Math.max(start, end), text) };
  },
  /** Tell every listener the draft as it is now: after quiet `write`s, so React catches up. */
  tell(): void {
    for (const cb of listeners) cb();
  },
  /** Move the caret without changing the words. */
  caret(start: number, end: number = start): void {
    draft.set(current.text, start, end);
  },
  subscribe(cb: () => void): () => void {
    listeners.add(cb);
    return () => listeners.delete(cb);
  },
  /** Tests only: back to empty, no listeners told. */
  reset(): void {
    current = EMPTY;
  },
};

/** The caret of the focused text box, if it holds exactly `text`; else the end of `text`. */
function caretFor(text: string): [number, number] {
  const el = typeof document === "undefined" ? null : document.activeElement;
  if (el instanceof HTMLTextAreaElement && el.value === text) return [el.selectionStart, el.selectionEnd];
  return [text.length, text.length];
}

/**
 * The draft's words as React state: `[text, setText]`, for a controlled text box. Setting keeps
 * the caret where the focused box has it, so the composer can put it back in the same place.
 *
 * It subscribes in a layout effect, inside the commit that mounts the box, and not in a passive
 * effect as useSyncExternalStore does. A box that is not yet listening when a key lands has React
 * put its old value back after the key's event, and the next key then writes that shorter text over
 * the draft: a lost keystroke (the arrival's e2e test caught exactly that).
 */
export function useDraftText(): [string, (text: string) => void] {
  // The state only makes the box render when the draft changes; it renders the draft itself, which
  // may be newer (a quiet `write`), so no render puts older words back in the box.
  const [, setLocal] = useState(() => current.text);
  useLayoutEffect(() => {
    const sync = () => setLocal(current.text);
    // A key that landed between this box's render and its commit is in the draft already.
    sync();
    return draft.subscribe(sync);
  }, []);
  const set = useCallback((t: string) => draft.set(t, ...caretFor(t)), []);
  return [current.text, set];
}

/**
 * Put the whole draft, and its caret, in a text box now, in the DOM: for the composer's commit on
 * arrival. Its render may be older than the last key pressed on Home, and the next key can reach
 * the box before React renders again; landing on the shorter text, that key would write it back
 * over the draft. React's own state catches up on the next render (useDraftText's listener), and
 * a key pressed before then still reads right, because the box already holds every character.
 */
/**
 * After any commit of a box that shows the draft: if the box holds other words, put the draft back
 * (words and caret). Every key writes the draft, so it is never older than the box; a render that
 * React worked out before the last keys and committed after them (a background transition, such as
 * a router update while the composer is in use, or the box's own focus render during the arrival's
 * hold) would otherwise leave the older words in the box, and the next key would write them back
 * over the draft: keys lost in the middle (WT-75, seen in CI on a slow runner).
 */
export function keepDraft(el: HTMLTextAreaElement | null): void {
  if (el && el.value !== current.text) fillBox(el);
}

/**
 * Pure: the draft after one key pressed with no text box to take it: a character (space
 * included) replaces the selection, Backspace and Delete remove it or the character beside the
 * caret. Null for any other key (Enter, arrows, Tab, shortcuts): it is not the draft's.
 */
export function typed(d: Draft, key: string): Draft | null {
  const { text, start, end } = d;
  if ([...key].length === 1) {
    const at = start + key.length;
    return { text: text.slice(0, start) + key + text.slice(end), start: at, end: at };
  }
  if (key === "Backspace" || key === "Delete") {
    if (start !== end) return { text: text.slice(0, start) + text.slice(end), start, end: start };
    if (key === "Backspace") return start === 0 ? d : { text: text.slice(0, start - 1) + text.slice(end), start: start - 1, end: start - 1 };
    return end === text.length ? d : { text: text.slice(0, start) + text.slice(end + 1), start, end: start };
  }
  return null;
}

const isTextBox = (el: Element | null): boolean =>
  typeof HTMLElement !== "undefined" && el instanceof HTMLElement && (el.isContentEditable || el.tagName === "TEXTAREA" || el.tagName === "INPUT");

/**
 * A key pressed during a trip while no text box has focus. Home's box leaves the document in the
 * commit that brings /nebula in, and the composer takes focus in that commit's layout effects,
 * which React can run later: it waits up to 500 ms for a font the new page starts to load (50 to
 * 170 ms on CI's runner, where every key typed in between landed on the page body and was lost;
 * decisions/WT-73.md, 2026-12-16 and 2026-12-19). The composer now takes the focus as soon as it is
 * in the document (AskBar's `watchForComposer`), so this is the net under it: such a key goes into
 * the draft, quietly, and the composer lands with it. Keys a text box takes are left to that box.
 */
function onStrayKey(e: KeyboardEvent): void {
  if (!arrival.pending || e.defaultPrevented || e.isComposing || e.metaKey || e.ctrlKey || e.altKey) return;
  if (isTextBox(document.activeElement)) return;
  const next = typed(current, e.key);
  if (!next) return;
  // Nothing else should act on it: a space would scroll the page, a focused button would click.
  e.preventDefault();
  draft.write(next.text, next.start, next.end);
}

function catchStrayKeys(on: boolean): void {
  if (typeof document === "undefined") return;
  if (on) document.addEventListener("keydown", onStrayKey, { capture: true });
  else document.removeEventListener("keydown", onStrayKey, { capture: true });
}

export function fillBox(el: HTMLTextAreaElement): void {
  const d = current;
  if (el.value !== d.text) el.value = d.text;
  el.setSelectionRange(d.start, d.end);
}

// ---------------------------------------------------------------------------------- the trigger

/** What an `input` event says about itself (InputEvent). */
export interface InputFacts {
  inputType: string;
  isComposing: boolean;
}

/**
 * The input types that put a printable character in the box: typing, a paste, a drop, the
 * system's replacement (autocorrect). Deleting, undo, a new line (Shift+Enter) and formatting
 * are not printable characters, so they stay on Home.
 */
const PRINTABLE = new Set(["insertText", "insertFromPaste", "insertFromDrop", "insertReplacementText", "insertFromYank"]);

/**
 * Whether an `input` event in Home's bar travels to /nebula (MOTION.md §9a): a printable
 * character, a paste counting as one; never while an input method is composing (the composed text
 * travels at compositionend, whole). A key pressed with ⌘ or Ctrl inserts nothing, so it never
 * reaches here as an insert, except ⌘V, which is a paste and counts.
 */
export function travelsOn(e: InputFacts): boolean {
  return !e.isComposing && PRINTABLE.has(e.inputType);
}

/** Whether `compositionend` travels: the input method finished and left text behind. */
export function travelsOnCompositionEnd(data: string | null | undefined): boolean {
  return typeof data === "string" && data.length > 0;
}

// ---------------------------------------------------------------------------------- the arrival

/**
 * How an arrival at /nebula moves:
 * - `first`: the first in this session with the sky moving: the glide (`slow`), the crossfade and the galaxy.
 * - `again`: a later one in the session: the glide and the crossfade on `base`, no galaxy.
 * - `instant`: reduced motion or a still sky: the route changes at once, and no galaxy.
 * Without view transitions a first arrival is still `first` (the galaxy plays), but nothing glides
 * (`glides`). The way back to Home is a browser traversal, which never starts a view transition
 * here: it changes the route at once, with the draft in the bar (docs/decisions/WT-73.md).
 */
export type ArrivalMode = "first" | "again" | "instant";

/** The sessionStorage key that says this tab has arrived once (MOTION.md §9a: "a second arrival"). */
export const ARRIVED_KEY = "glint.nebula.arrived";

/** Which bar the words travelled from: the hero's, or the closing one at the foot of Home. */
export type BarId = string;

export interface Arrival {
  mode: ArrivalMode;
  /** The Home bar the words came from. */
  from: BarId | null;
  /** True from the trigger until the composer has taken the words. */
  pending: boolean;
  /**
   * Whether the bar may glide: false when it sat partly under the top bar (its glide would cross
   * it). The composer also drops the glide when its width is not `width` (the text would stretch).
   */
  glide: boolean;
  /** The travelling bar's width, px, when it left. */
  width: number;
}

const NONE: Arrival = Object.freeze({ mode: "instant", from: null, pending: false, glide: false, width: 0 });
let arrival: Arrival = NONE;

/** Pure: the mode an arrival takes. */
export function arrivalMode(o: { still: boolean; arrivedBefore: boolean }): ArrivalMode {
  if (o.still) return "instant";
  return o.arrivedBefore ? "again" : "first";
}

/**
 * Whether the bar glides: only with the sky moving, in a browser with view transitions, from a bar
 * nothing is drawn over. Otherwise the route changes at once (MOTION.md §9a).
 */
export function glides(o: { mode: ArrivalMode; viewTransitions: boolean; covered: boolean }): boolean {
  return o.mode !== "instant" && o.viewTransitions && !o.covered;
}

const storage = (): Storage | null => {
  try {
    return typeof window === "undefined" ? null : window.sessionStorage;
  } catch {
    return null;
  }
};

/** The timer that clears the arrival's marks on <html>, so a new trip can cancel the last one's. */
let unmark: ReturnType<typeof setTimeout> | null = null;
const abandoned = new Set<() => void>();

function clearMarks(): void {
  if (unmark !== null) clearTimeout(unmark);
  unmark = null;
  if (typeof document === "undefined") return;
  delete document.documentElement.dataset.arrival;
  delete document.documentElement.dataset.arrivalGlide;
}

export const arrivals = {
  get: (): Arrival => arrival,
  /** Has this tab arrived at /nebula from Home before? */
  arrivedBefore: (): boolean => storage()?.getItem(ARRIVED_KEY) === "1",
  /** The trigger fired: remember the mode and the bar, and that this tab has now arrived once. */
  start(mode: ArrivalMode, from: BarId | null, o: { glide?: boolean; width?: number } = {}): void {
    clearMarks();
    arrival = { mode, from, pending: true, glide: o.glide ?? mode !== "instant", width: o.width ?? 0 };
    // Until the composer lands, a key no text box takes still reaches the draft.
    catchStrayKeys(true);
    storage()?.setItem(ARRIVED_KEY, "1");
    // The marks the arrival's CSS keys on (sky.css): the mode, and no glide when it may not.
    if (mode !== "instant" && typeof document !== "undefined") {
      document.documentElement.dataset.arrival = mode;
      if (!arrival.glide) document.documentElement.dataset.arrivalGlide = "off";
    }
  },
  /** The composer found its box a different width from the travelling bar's: no glide. */
  noGlide(): void {
    if (typeof document !== "undefined" && document.documentElement.dataset.arrival) document.documentElement.dataset.arrivalGlide = "off";
  },
  /** The marks go `ms` after landing (the galaxy, and a frame to spare); a later route change is a plain one. */
  unmarkAfter(ms: number): void {
    if (unmark !== null) clearTimeout(unmark);
    unmark = setTimeout(clearMarks, ms);
  },
  /**
   * The trip went somewhere else (Back, or another link, before /nebula committed): nothing is
   * pending, the marks go, and Home's bars may travel again. The draft stays.
   */
  abandon(): void {
    if (!arrival.pending) return;
    arrival = NONE;
    catchStrayKeys(false);
    clearMarks();
    for (const f of abandoned) f();
  },
  /** Told when a trip is abandoned. Returns the unsubscribe. */
  onAbandon(f: () => void): () => void {
    abandoned.add(f);
    return () => abandoned.delete(f);
  },
  /** The page the words went to has them: nothing is pending. The mode is kept for the CSS until `clear`. */
  land(): Arrival {
    const was = arrival;
    arrival = { ...arrival, pending: false };
    catchStrayKeys(false);
    return was;
  },
  clear(): void {
    arrival = NONE;
    catchStrayKeys(false);
    clearMarks();
  },
};
