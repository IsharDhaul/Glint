"use client";

import { type FormEvent, type KeyboardEvent, type ReactNode, type RefObject, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import { useReducedMotion } from "@/components/ui/motion";

// The prompt bar (WT-59, docs/design/DUNE.md §1; a composer since WT-72; Claude's shape since
// WT-75): a real form with a labelled, growing text box. What it does with the text is the
// caller's (Home's `ask()`, or a message to Nebula on /nebula); this is the box (the text, a quiet
// "+" that starts a filing request, the send button), the caller's pickers under it as quiet
// buttons, and the line that says what will happen before anything is sent. Home and /nebula use
// it at one size (WT-73 glides between them): the pickers sit outside the box, so the box that
// glides is the same on both.

/** The text box grows with what is typed, up to this many lines, then scrolls. */
export const MAX_LINES = 8;

export type PromptState = "idle" | "previewing" | "sent" | "miss";

/** One character at a time, the four example prompts in turn, while the bar is empty and unfocused. */
const TYPE_MS = 42;
const ERASE_MS = 16;
const HOLD_MS = 2200;
const GAP_MS = 420;

function Ghost({ examples, paused }: { examples: readonly string[]; paused: boolean }) {
  const reduced = useReducedMotion();
  const [shown, setShown] = useState(examples[0] ?? "");
  const [visible, setVisible] = useState(true);
  const box = useRef<HTMLSpanElement>(null);
  const step = useRef({ i: 0, n: (examples[0] ?? "").length, typing: false });

  // Only while it can be seen: off screen or in a background tab it waits.
  useEffect(() => {
    const el = box.current;
    if (!el || typeof IntersectionObserver !== "function") return;
    const io = new IntersectionObserver(([e]) => setVisible(Boolean(e?.isIntersecting)));
    io.observe(el);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    if (paused || reduced || !visible || examples.length === 0) return;
    let timer = 0;
    const s = step.current;
    const tick = () => {
      const full = examples[s.i % examples.length] ?? "";
      if (s.typing) {
        s.n += 1;
        setShown(full.slice(0, s.n));
        if (s.n >= full.length) {
          s.typing = false;
          timer = window.setTimeout(tick, HOLD_MS);
        } else timer = window.setTimeout(tick, TYPE_MS);
      } else {
        s.n -= 1;
        setShown(full.slice(0, Math.max(0, s.n)));
        if (s.n <= 0) {
          s.i += 1;
          s.n = 0;
          s.typing = true;
          timer = window.setTimeout(tick, GAP_MS);
        } else timer = window.setTimeout(tick, ERASE_MS);
      }
    };
    // The first example is already in the page (server-rendered); start by holding it.
    timer = window.setTimeout(tick, HOLD_MS);
    return () => window.clearTimeout(timer);
  }, [paused, reduced, visible, examples]);

  return (
    <span ref={box} aria-hidden className={`pointer-events-none absolute inset-0 truncate text-muted ${paused ? "invisible" : ""}`}>
      {/* The caret is the typed text's own right edge: that box grows as letters arrive and its
          start never moves, so typing is no layout shift. */}
      <span className={reduced ? "" : "border-r-2 border-brand-soft/80 pr-px"}>{shown}</span>
    </span>
  );
}

export function PromptBar({
  id,
  value,
  onChange,
  onSubmit,
  onAddFiling,
  examples,
  placeholder,
  state = "idle",
  status,
  inputRef,
  barRef,
  below,
  sendDisabled = false,
  afterCommit,
  label = "Ask Nebula",
  className = "",
}: {
  id: string;
  value: string;
  onChange: (v: string) => void;
  onSubmit: (text: string) => void;
  /** "Add a filing": the caller starts a filing request in the bar. */
  onAddFiling: () => void;
  /** Full requests the placeholder types in turn (Home). */
  examples?: readonly string[];
  /** A still placeholder instead of the typed examples (/nebula: "How can I help you today?"). */
  placeholder?: string;
  state?: PromptState;
  /** What will happen, said before sending; or what happened. */
  status?: ReactNode;
  inputRef?: RefObject<HTMLTextAreaElement | null>;
  /** The bar's box, for the sky's working state (setWork('sent', barRef)). */
  barRef?: RefObject<HTMLFormElement | null>;
  /** Under the box, on the right: the model and effort pickers (WT-72), as quiet buttons. */
  below?: ReactNode;
  /** Typing goes on, but Enter and the send button wait (Nebula is still answering). */
  sendDisabled?: boolean;
  /** Called with the text box after every commit of the bar (the draft's `keepDraft`). */
  afterCommit?: (el: HTMLTextAreaElement | null) => void;
  label?: string;
  className?: string;
}) {
  const [focused, setFocused] = useState(false);
  const statusId = `${id}-status`;
  const sent = state === "sent";
  const blocked = sent || sendDisabled;
  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    if (value.trim() && !blocked) onSubmit(value.trim());
  };
  // Enter sends; Shift+Enter is a new line. Not while an input method is composing a character.
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing || e.keyCode === 229) return;
    e.preventDefault();
    submit();
  };
  const own = useRef<HTMLTextAreaElement>(null);
  const box = inputRef ?? own;
  // After every commit, before paint (no deps on purpose): the caller may put newer words back.
  useLayoutEffect(() => afterCommit?.(box.current));
  // The box is as tall as its text, from one line to MAX_LINES, before paint: growing follows the
  // typing (so it is not a layout shift) and nothing is drawn at the old height.
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    el.style.height = "auto";
    const line = parseFloat(getComputedStyle(el).lineHeight) || 34;
    const max = line * MAX_LINES;
    el.style.height = `${Math.min(el.scrollHeight, max)}px`;
    el.style.overflowY = el.scrollHeight > max + 1 ? "auto" : "hidden";
  }, [value, box]);
  return (
    <div className={className}>
      <form
        ref={barRef}
        onSubmit={submit}
        aria-label={label}
        data-state={state}
        className="prompt-bar relative flex min-h-25 flex-col justify-between gap-3 rounded-[18px] bg-raised-sky px-4 pt-3.5 pb-3 text-left shadow-lift ring-1 ring-line transition-[box-shadow] duration-(--dur-fast) focus-within:ring-brand-soft/60"
      >
        <label htmlFor={id} className="sr-only">
          {label}
        </label>
        <div className="relative px-1 text-section">
          <textarea
            ref={box}
            id={id}
            rows={1}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={onKeyDown}
            onFocus={() => setFocused(true)}
            onBlur={() => setFocused(false)}
            autoComplete="off"
            spellCheck={false}
            enterKeyHint="send"
            placeholder={placeholder}
            aria-describedby={status ? statusId : undefined}
            readOnly={sent}
            className={`block w-full resize-none overflow-hidden bg-transparent py-0.5 text-ink outline-none focus-visible:shadow-none ${placeholder ? "placeholder:text-muted" : "placeholder:text-transparent"}`}
          />
          {!placeholder && examples && <Ghost examples={examples} paused={focused || value.length > 0} />}
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onAddFiling}
            aria-label="Add a filing"
            title="Add a filing"
            className="ghost inline-flex size-8 items-center justify-center text-ink-soft"
          >
            <Icon name="plus" className="text-[1rem]" />
          </button>
          <span className="flex-1" />
          <button
            type="submit"
            aria-label={`${label}: send`}
            disabled={blocked}
            data-empty={value.trim() ? undefined : ""}
            className="inline-flex size-8 items-center justify-center rounded-[10px] bg-brand text-on-brand transition-[background-color,opacity,scale] duration-(--dur-instant) hover:bg-brand-soft active:scale-[0.97] disabled:opacity-50 data-empty:opacity-50"
          >
            <Icon name="arrow-up" weight={600} className="text-[0.9375rem]" />
          </button>
        </div>
      </form>
      {/* Outside the box, so the box is one size on Home and /nebula (WT-73's glide). Room is kept
          even before the pickers load, so nothing below moves as they arrive. */}
      {below !== undefined && <div className="mt-2 flex min-h-9 flex-wrap items-center justify-end gap-1">{below}</div>}
      {/* Room is kept for the line, so a sentence arriving never pushes the page down. It sits on a
          chip: it can carry a figure (a cost), and a figure never sits straight on the sky. */}
      <div className="mt-2 flex min-h-24 items-start justify-center sm:min-h-14">
        <p id={statusId} role="status" aria-live="polite" className={`max-w-full rounded-control px-3 py-1.5 text-label text-ink-soft empty:hidden ${status ? "bg-raised-sky ring-1 ring-line" : ""}`}>
          {status}
        </p>
      </div>
    </div>
  );
}
