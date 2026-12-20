"use client";

import { useRouter } from "next/navigation";
import { type RefObject, useEffect, useLayoutEffect, useRef, useState, ViewTransition } from "react";
import { flushSync } from "react-dom";
import { NebulaPickers } from "@/components/nebula/chat/Pickers";
import { noteLeaving } from "@/components/sky/SkyPage";
import { useSky, useSkyStill } from "@/components/sky/SkyProvider";
import { useSkyFocus } from "@/components/sky/useSkyFocus";
import { prefersReducedMotion } from "@/components/ui/motion";
import { PromptBar, type PromptState } from "@/components/ui/PromptBar";
import { DURATION } from "@/lib/motion/tokens";
import { arrivalMode, arrivals, COMPOSER_ID, draft, fillBox, glides, keepDraft, travelsOn, travelsOnCompositionEnd, useDraftText } from "@/lib/nebula/draft";

// Home's prompt bar (WT-59; the arrival since WT-73, docs/design/MOTION.md §9a). Typing in it
// carries you to Nebula's page with your words: the first printable character (a paste counts;
// not while an input method composes, not a shortcut) writes the draft and opens /nebula, where
// the composer takes the words, the focus and the caret in the same commit. Enter and the example
// chips travel too. Travelling sends nothing and calls no model (CHAT.md C5); on /nebula, Enter does.

export const EXAMPLES = ["Find quality compounders under 20x earnings", "What protects Adobe's margin?", "Pitch Adobe long, ten slides", "Should the fund buy Adobe?"] as const;

/** "Add a filing" starts a filing request; the company is the user's to type. */
export const FILING_START = "Read the annual report of ";

/** Where the words go. */
export const NEBULA_PATH = "/nebula";

/** What the line under the bar says while the page changes (MOTION.md §9: the text says what the sky shows). */
export const TRAVELLING_TEXT = "Opening Nebula with your words. Nothing is sent until you send it there.";

/**
 * Phones and tablets travel on send, not on the first character: moving focus between two text
 * boxes outside a tap drops the on-screen keyboard on iOS (CHAT.md §8; the decisions file says how
 * this was decided).
 */
export const travelsOnSend = (): boolean => typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches;

/** The view-transition name the two bars share while the words travel, and the class its CSS keys on (sky.css). */
export const BAR_NAME = "nebula-bar";

/** How long the arrival's marks stay on <html> after the composer lands: the galaxy, and a frame to spare. */
const ARRIVAL_MS = DURATION.scene + DURATION.instant;

/**
 * Whether a bar is partly under something drawn over it (the sticky top bar): its glide would be
 * drawn across that, so it doesn't glide. Event time: reads layout once, at the trigger.
 */
function covered(bar: Element): boolean {
  const r = bar.getBoundingClientRect();
  if (r.top < 0) return true;
  const hit = document.elementFromPoint(r.left + r.width / 2, r.top + 2);
  return hit !== null && !bar.contains(hit);
}

/**
 * The bar, wrapped for the glide. The composer always has the name; Home's bar has it only while
 * the words travel, so no other route change pairs the two (MOTION.md §1 rule 1: this move only).
 * Leaving /nebula for any other page pairs it with nothing, and `exit="none"` animates nothing.
 */
export function SharedBar({ named, children }: { named: boolean; children: React.ReactNode }) {
  return (
    <ViewTransition name={named ? BAR_NAME : undefined} share={BAR_NAME} enter="none" exit="none" update="none" default="none" onShare={glideStarted}>
      {children}
    </ViewTransition>
  );
}

export function AskBar({ id, shortcut = false, inputRef: given, className = "" }: { id: string; shortcut?: boolean; inputRef?: RefObject<HTMLTextAreaElement | null>; className?: string }) {
  const router = useRouter();
  const still = useSkyStill();
  const own = useRef<HTMLTextAreaElement>(null);
  const input = given ?? own;
  const bar = useRef<HTMLFormElement>(null);
  const [text, setText] = useDraftText();
  const [state, setState] = useState<PromptState>("idle");
  // The shared name, only while the words travel from this bar.
  const [named, setNamed] = useState(false);
  // Dust frames the prompt bar (MOTION.md §5, acts 0 and 6); it is not a stop on the rail.
  useSkyFocus(bar, { rail: false });

  // The page the words go to is ready before anyone types.
  useEffect(() => {
    router.prefetch(NEBULA_PATH);
  }, [router]);

  // ⌘K on Home: the first press focuses the bar; with the bar focused the palette has it (WT-59's decisions file).
  useEffect(() => {
    if (!shortcut) return;
    const onKey = (e: KeyboardEvent) => {
      if (!((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k")) return;
      // In either bar ⌘K is the palette's; elsewhere on Home it focuses this one.
      if (document.activeElement?.closest(".prompt-bar") || document.querySelector("[role='dialog']")) return;
      e.preventDefault();
      input.current?.focus();
    };
    document.addEventListener("keydown", onKey, { capture: true });
    return () => document.removeEventListener("keydown", onKey, { capture: true });
  }, [shortcut, input]);

  // One trip: a second trigger while the page changes does nothing, from this bar or Home's other
  // one. The bar keeps taking keys meanwhile (it is never read-only), and every key lands in the draft.
  const travelling = useRef(false);
  // A trip that went somewhere else (Back, or another link, first) frees the bar again.
  useEffect(
    () =>
      arrivals.onAbandon(() => {
        stopWatching();
        travelling.current = false;
        setNamed(false);
        setState("idle");
      }),
    [],
  );
  // `words`: a chip's; otherwise the box's, as they are now. Read after the guard, so a second
  // trigger while travelling changes nothing.
  const travel = (words?: string) => {
    if (travelling.current || arrivals.get().pending) return;
    travelling.current = true;
    const el = input.current;
    if (words !== undefined) draft.set(words);
    else if (el) draft.set(el.value, el.selectionStart, el.selectionEnd);
    const mode = arrivalMode({ still: still || prefersReducedMotion(), arrivedBefore: arrivals.arrivedBefore() });
    const glide = glides({ mode, viewTransitions: typeof document.startViewTransition === "function", covered: bar.current === null || covered(bar.current) });
    noteLeaving();
    // The marks the arrival's CSS keys on (set by `start`), and the name, before the route changes.
    arrivals.start(mode, id, { glide, width: bar.current?.getBoundingClientRect().width ?? 0 });
    watchForComposer();
    if (mode !== "instant") flushSync(() => setNamed(true));
    setState("sent");
    router.push(NEBULA_PATH);
  };
  const latest = useRef(travel);
  useLayoutEffect(() => {
    latest.current = travel;
  });

  // The trigger reads the input event itself: what kind of input it was, and whether an input
  // method is composing. The composed text travels whole when the composition ends.
  useEffect(() => {
    const el = input.current;
    if (!el) return;
    const onInput = (e: Event) => {
      const ie = e as InputEvent;
      // A trip under way: the key goes to the draft quietly and no further. React would restore its
      // controlled box and flush its work at once, and that skips the glide if it is still preparing.
      // The composer mounts with the whole draft.
      if (arrivals.get().pending) {
        e.stopPropagation();
        draft.write(el.value, el.selectionStart, el.selectionEnd);
        return;
      }
      // Every input writes the draft here, from the box itself. React's onChange can't be relied on
      // for this: once the new page has rendered and waits to commit, it stops reaching this box,
      // and the keys pressed in that moment would be in the box and nowhere else (the e2e test
      // lost exactly those).
      draft.set(el.value, el.selectionStart, el.selectionEnd);
      if (!travelsOnSend() && travelsOn({ inputType: ie.inputType ?? "", isComposing: ie.isComposing })) latest.current();
    };
    const onEnd = (e: CompositionEvent) => {
      if (!travelsOnSend() && travelsOnCompositionEnd(e.data)) latest.current();
    };
    // The caret, as it moves: the composer puts it back where it was.
    const onSelection = () => {
      if (document.activeElement !== el || el.value !== draft.get().text) return;
      if (arrivals.get().pending) draft.write(el.value, el.selectionStart, el.selectionEnd);
      else draft.caret(el.selectionStart, el.selectionEnd);
    };
    el.addEventListener("input", onInput);
    el.addEventListener("compositionend", onEnd);
    document.addEventListener("selectionchange", onSelection);
    return () => {
      el.removeEventListener("input", onInput);
      el.removeEventListener("compositionend", onEnd);
      document.removeEventListener("selectionchange", onSelection);
    };
  }, [input]);

  return (
    <div className={className}>
      {/* The composer's width (WT-72's measure), so the bar only translates on the way. */}
      <div className="mx-auto w-full max-w-168">
        <SharedBar named={named}>
          <PromptBar
            id={id}
            value={text}
            onChange={setText}
            onSubmit={() => travel()}
            onAddFiling={() => {
              draft.set(FILING_START);
              const el = input.current;
              if (el) {
                el.focus();
                requestAnimationFrame(() => el.setSelectionRange(FILING_START.length, FILING_START.length));
              }
            }}
            examples={EXAMPLES}
            afterCommit={keepDraft}
            state={state === "sent" ? "previewing" : "idle"}
            status={state === "sent" ? TRAVELLING_TEXT : null}
            inputRef={input}
            barRef={bar}
            below={<NebulaPickers />}
          />
        </SharedBar>
      </div>
      <ul aria-label="Examples" className="group/examples mt-4 flex flex-wrap justify-center gap-2.5">
        {EXAMPLES.map((ex) => (
          <li key={ex}>
            <button
              type="button"
              onClick={() => {
                // A chip travels with its words in the composer; it sends nothing (CHAT.md C5).
                travel(ex);
              }}
              className="inline-flex h-9.5 items-center rounded-full bg-ground/55 px-3.75 text-label text-ink-soft ring-1 ring-line transition-[color,box-shadow,translate] duration-(--dur-fast) ease-(--ease-standard) hover:text-ink hover:ring-line-strong focus-visible:text-ink pointer-fine:hover:-translate-y-0.5"
            >
              {ex}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Ends the composer's hold (`holdKeys`), if one is on; `tell` false leaves React untold (another hold follows). */
let endHold: ((tell?: boolean) => void) | null = null;

/**
 * The glide has started: React calls this (SharedBar's `onShare`) as it lets go of the transition,
 * after which a render no longer cancels it.
 */
function glideStarted(): void {
  endHold?.();
}

/**
 * From the composer's landing until the glide starts, its keys go to the draft quietly. React
 * holds the view transition until the browser has captured the new page, and any render before
 * then cancels it: a controlled text box renders on every key. The composer shows each key all the
 * same (the box is the DOM's), and React catches up when the hold ends: when the glide starts, at
 * the latest after the arrival, or at once on Enter, so the words sent are the words in the box.
 *
 * `early`: the hold before the composer has landed (`watchForComposer`). Its layout effects haven't
 * run, so there is nothing to send from yet: Enter does nothing, as it does on Home during a trip.
 */
function holdKeys(el: HTMLTextAreaElement, early = false): void {
  endHold?.(false);
  const onInput = (e: Event) => {
    e.stopPropagation();
    draft.write(el.value, el.selectionStart, el.selectionEnd);
  };
  const onKey = (e: KeyboardEvent) => {
    if (e.key !== "Enter" || e.shiftKey || e.isComposing || e.keyCode === 229) return;
    if (early) {
      e.preventDefault();
      e.stopPropagation();
    } else flushSync(() => end());
  };
  const timer = window.setTimeout(() => end(), ARRIVAL_MS);
  function end(tell = true) {
    el.removeEventListener("input", onInput);
    el.removeEventListener("keydown", onKey);
    window.clearTimeout(timer);
    if (endHold === end) endHold = null;
    if (tell) draft.tell();
  }
  el.addEventListener("input", onInput);
  el.addEventListener("keydown", onKey);
  endHold = end;
}

/** The words, the focus and the caret, into the composer's box. Focusing can move the caret, so it is put back. */
function takeWords(el: HTMLTextAreaElement): void {
  fillBox(el);
  el.focus({ preventScroll: true });
  fillBox(el);
}

/** Watches the document for the composer's box while a trip is pending (`watchForComposer`). */
let watching: MutationObserver | null = null;

function stopWatching(): void {
  watching?.disconnect();
  watching = null;
}

/**
 * From the trigger until the composer lands: the moment its box is in the document, it gets the
 * words, the focus and the caret, and its keys go to the draft (an early `holdKeys`).
 *
 * The composer takes them in its layout effect (`useArrivalLanding`), normally in the same task as
 * the commit that removes Home's box. But React can put the new page in the document and then
 * wait before it runs layout effects: up to 500 ms, for a font the page starts to load or an image
 * (react-dom's `startViewTransition`). Home's box is gone by then and nothing has the focus, so
 * keys pressed in that wait went to <body> and were lost from the middle of the text. /nebula's
 * greeting is in a weight Home doesn't load, so a first arrival waited wherever React's check
 * really lays the page out: Chromium with classic scrollbars (Linux, Windows), not macOS, which
 * is why only CI lost keys (docs/decisions/WT-73.md, 2026-12-19).
 *
 * An observer's callback is a microtask: it runs as React's update returns, before the browser can
 * deliver another key. When there was no wait the composer has landed already, and this does nothing.
 */
function watchForComposer(): void {
  stopWatching();
  if (typeof MutationObserver !== "function") return;
  watching = new MutationObserver(() => {
    if (!arrivals.get().pending) return stopWatching();
    const el = document.getElementById(COMPOSER_ID);
    if (!(el instanceof HTMLTextAreaElement)) return;
    stopWatching();
    takeWords(el);
    holdKeys(el, true);
  });
  watching.observe(document.body, { childList: true, subtree: true });
}

/**
 * The composer's side of the arrival: on the commit that mounts it after a trip from Home, it takes
 * the whole draft, the focus and the caret, in a layout effect (so before any key can land
 * anywhere else). Returns the
 * arrival it landed, or null when the page was opened some other way.
 */
export function useArrivalLanding(input: RefObject<HTMLTextAreaElement | null>) {
  const [landed] = useState(() => (arrivals.get().pending ? arrivals.get() : null));
  const sky = useSky();
  useLayoutEffect(() => {
    if (!arrivals.get().pending) return;
    stopWatching();
    const a = arrivals.land();
    // The marks go once the galaxy is done; a later route change is a plain one.
    arrivals.unmarkAfter(ARRIVAL_MS);
    const el = input.current;
    if (!el) return;
    // Two bars of different widths would stretch the text in flight: then no glide, the bar is in
    // its place at once (a window between the breakpoints where the two paddings differ).
    const form = el.closest("form");
    if (a.mode !== "instant" && form && Math.abs(form.getBoundingClientRect().width - a.width) > 0.5) arrivals.noGlide();
    // The galaxy, the first time in a session with the sky moving: it turns round the bar's box,
    // which the sky watches from here (MOTION.md §9a).
    if (a.mode === "first" && form) sky.arrive({ current: form });
    // Every key pressed since the trigger is in the draft: Home's box wrote it, then an early hold.
    takeWords(el);
    if (a.mode !== "instant" && document.documentElement.dataset.arrivalGlide !== "off") holdKeys(el);
    // No glide to wait for: an early hold ends here, and React hears the draft.
    else endHold?.();
  }, [input, sky]);
  return { landed };
}
