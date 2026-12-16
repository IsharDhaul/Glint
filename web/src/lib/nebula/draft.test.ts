import { afterEach, describe, expect, it, vi } from "vitest";
import { arrivalMode, arrivals, draft, glides, keepDraft, travelsOn, travelsOnCompositionEnd, typed } from "./draft";

afterEach(() => {
  draft.reset();
  arrivals.clear();
});

describe("the draft store", () => {
  it("write sets the words and the caret and tells no listener (a key during a trip); tell catches them up", () => {
    const heard: string[] = [];
    const off = draft.subscribe(() => heard.push(draft.get().text));
    draft.write("What", 2);
    expect(draft.get()).toEqual({ text: "What", start: 2, end: 2 });
    expect(heard).toEqual([]);
    draft.write("What?");
    draft.tell();
    expect(heard).toEqual(["What?"]);
    off();
  });

  it("starts empty, and the caret defaults to the end of the words", () => {
    expect(draft.get()).toEqual({ text: "", start: 0, end: 0 });
    draft.set("What protects");
    expect(draft.get()).toEqual({ text: "What protects", start: 13, end: 13 });
  });

  it("keeps a caret or a selection, clamped to the words", () => {
    draft.set("Adobe", 2, 4);
    expect(draft.get()).toEqual({ text: "Adobe", start: 2, end: 4 });
    draft.set("Adobe", 9, 12);
    expect(draft.get()).toEqual({ text: "Adobe", start: 5, end: 5 });
    draft.set("Adobe", 3, 1); // an end before the start is the start
    expect(draft.get()).toEqual({ text: "Adobe", start: 3, end: 3 });
    draft.caret(1);
    expect(draft.get()).toEqual({ text: "Adobe", start: 1, end: 1 });
  });

  it("tells its listeners about a change, once, and not about the same value", () => {
    let heard = 0;
    const off = draft.subscribe(() => heard++);
    draft.set("a");
    draft.set("a");
    draft.set("ab");
    draft.caret(1);
    off();
    draft.set("abc");
    expect(heard).toBe(3);
  });

  it("hands each change a new object, so React sees it", () => {
    draft.set("a");
    const before = draft.get();
    draft.set("ab");
    expect(draft.get()).not.toBe(before);
  });
});

describe("which input travels (MOTION.md §9a trigger)", () => {
  it("a printable character does, and a paste or a drop counts", () => {
    for (const inputType of ["insertText", "insertFromPaste", "insertFromDrop", "insertReplacementText"]) expect(travelsOn({ inputType, isComposing: false })).toBe(true);
  });

  it("not while an input method is composing; the composed text travels whole at compositionend", () => {
    expect(travelsOn({ inputType: "insertCompositionText", isComposing: true })).toBe(false);
    expect(travelsOn({ inputType: "insertText", isComposing: true })).toBe(false);
    expect(travelsOn({ inputType: "insertCompositionText", isComposing: false })).toBe(false);
    expect(travelsOnCompositionEnd("日本")).toBe(true);
    expect(travelsOnCompositionEnd("")).toBe(false);
    expect(travelsOnCompositionEnd(null)).toBe(false);
  });

  it("deleting, undo, a new line and formatting stay on Home", () => {
    for (const inputType of ["deleteContentBackward", "deleteContentForward", "deleteByCut", "historyUndo", "historyRedo", "insertLineBreak", "insertParagraph", "formatBold", ""])
      expect(travelsOn({ inputType, isComposing: false })).toBe(false);
  });
});

describe("the arrival's mode", () => {
  it("first with the sky moving, again after that, at once under reduced motion or on a still sky", () => {
    expect(arrivalMode({ still: false, arrivedBefore: false })).toBe("first");
    expect(arrivalMode({ still: false, arrivedBefore: true })).toBe("again");
    expect(arrivalMode({ still: true, arrivedBefore: false })).toBe("instant");
    expect(arrivalMode({ still: true, arrivedBefore: true })).toBe("instant");
  });

  it("the bar glides only with the sky moving, view transitions, and nothing over it; without view transitions the galaxy still plays", () => {
    expect(glides({ mode: "first", viewTransitions: true, covered: false })).toBe(true);
    expect(glides({ mode: "again", viewTransitions: true, covered: false })).toBe(true);
    expect(glides({ mode: "first", viewTransitions: false, covered: false })).toBe(false);
    expect(glides({ mode: "first", viewTransitions: true, covered: true })).toBe(false);
    expect(glides({ mode: "instant", viewTransitions: true, covered: false })).toBe(false);
    // The galaxy keys on the mode alone: without view transitions a first arrival is still "first".
    expect(arrivalMode({ still: false, arrivedBefore: false })).toBe("first");
  });

  it("start marks it pending with the bar it came from; land hands it over once", () => {
    arrivals.start("first", "ask", { width: 712 });
    expect(arrivals.get()).toEqual({ mode: "first", from: "ask", pending: true, glide: true, width: 712 });
    expect(arrivals.land()).toEqual({ mode: "first", from: "ask", pending: true, glide: true, width: 712 });
    expect(arrivals.get().pending).toBe(false);
    arrivals.clear();
    expect(arrivals.get()).toEqual({ mode: "instant", from: null, pending: false, glide: false, width: 0 });
  });

  it("an instant arrival never glides; a bar under the top bar can be told not to", () => {
    arrivals.start("instant", "ask");
    expect(arrivals.get().glide).toBe(false);
    arrivals.start("first", "ask", { glide: false });
    expect(arrivals.get().glide).toBe(false);
  });
});

describe("a trip's lifecycle: the marks on <html>, landing, and a trip that goes elsewhere", () => {
  // The unit tests run in Node: a stand-in for the one thing the marks touch.
  const withDocument = () => {
    const dataset: Record<string, string> = {};
    vi.stubGlobal("document", { documentElement: { dataset }, addEventListener() {}, removeEventListener() {} });
    return dataset;
  };
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("start marks <html> with the mode, and `off` when it may not glide; an instant trip marks nothing", () => {
    const marks = withDocument();
    arrivals.start("first", "ask", { glide: false });
    expect(marks).toEqual({ arrival: "first", arrivalGlide: "off" });
    arrivals.start("instant", "ask");
    expect(marks).toEqual({});
  });

  it("the marks go after landing; a new trip cancels the last one's timer, so it keeps its own marks", () => {
    vi.useFakeTimers();
    const marks = withDocument();
    arrivals.start("first", "ask");
    arrivals.land();
    arrivals.unmarkAfter(780);
    vi.advanceTimersByTime(300);
    // Back to Home and typing again, before the first trip's marks would have gone.
    arrivals.start("again", "ask");
    vi.advanceTimersByTime(600);
    expect(marks).toEqual({ arrival: "again" });
    arrivals.land();
    arrivals.unmarkAfter(780);
    vi.advanceTimersByTime(780);
    expect(marks).toEqual({});
  });

  it("abandon: nothing pending, the marks go, Home's bars are told; the draft stays; a landed trip is left alone", () => {
    const marks = withDocument();
    const told = vi.fn();
    const off = arrivals.onAbandon(told);
    draft.set("What");
    arrivals.start("first", "ask");
    arrivals.abandon();
    expect(arrivals.get().pending).toBe(false);
    expect(marks).toEqual({});
    expect(told).toHaveBeenCalledTimes(1);
    expect(draft.get().text).toBe("What");
    arrivals.start("again", "ask");
    arrivals.land();
    arrivals.abandon();
    expect(told).toHaveBeenCalledTimes(1);
    expect(marks).toEqual({ arrival: "again" });
    off();
  });
});

describe("keepDraft (WT-75)", () => {
  /** A stand-in for the text box: its words and its caret, as fillBox sets them. */
  const box = (value: string) => {
    const el = { value, selectionStart: value.length, selectionEnd: value.length, setSelectionRange(s: number, e: number) { el.selectionStart = s; el.selectionEnd = e; } };
    return el as unknown as HTMLTextAreaElement & { selectionStart: number; selectionEnd: number };
  };

  it("puts the newer draft back in a box a stale commit left behind, caret and all", () => {
    draft.reset();
    draft.write("What protects Adobe's margin", 28);
    const el = box("What ");
    keepDraft(el);
    expect([el.value, el.selectionStart, el.selectionEnd]).toEqual(["What protects Adobe's margin", 28, 28]);
  });

  it("leaves a box that already shows the draft alone, caret included", () => {
    draft.reset();
    draft.set("Pitch Adobe", 3);
    const el = box("Pitch Adobe");
    el.setSelectionRange(5, 5);
    keepDraft(el);
    expect([el.selectionStart, el.selectionEnd]).toEqual([5, 5]);
    keepDraft(null); // no box yet: nothing to do
  });
});

describe("typed: a key with no text box to take it", () => {
  const d = (text: string, start = text.length, end = start) => ({ text, start, end });

  it("a character goes in at the caret, or replaces the selection; a space is a character", () => {
    expect(typed(d("What"), " ")).toEqual(d("What "));
    expect(typed(d("Wat", 1), "h")).toEqual(d("What", 2));
    expect(typed(d("What is", 5, 7), "?")).toEqual(d("What ?", 6));
    expect(typed(d(""), "😀")).toEqual(d("😀"));
  });

  it("Backspace and Delete take the selection, or the character beside the caret, and stop at the ends", () => {
    expect(typed(d("What"), "Backspace")).toEqual(d("Wha"));
    expect(typed(d("What", 0), "Backspace")).toEqual(d("What", 0));
    expect(typed(d("What", 1), "Delete")).toEqual(d("Wat", 1));
    expect(typed(d("What"), "Delete")).toEqual(d("What"));
    expect(typed(d("What is", 4, 7), "Backspace")).toEqual(d("What", 4));
  });

  it("any other key is not the draft's", () => {
    for (const key of ["Enter", "Tab", "ArrowLeft", "Shift", "Escape", "F5"]) expect(typed(d("What"), key)).toBeNull();
  });
});

describe("stray keys during a trip (keys that land on no text box)", () => {
  /** A stand-in document: its capture keydown listeners, and what has focus. */
  function fakeDocument(active: unknown) {
    const listeners = new Set<(e: KeyboardEvent) => void>();
    const doc = {
      activeElement: active,
      documentElement: { dataset: {} as Record<string, string> },
      addEventListener: (_: string, f: (e: KeyboardEvent) => void) => listeners.add(f),
      removeEventListener: (_: string, f: (e: KeyboardEvent) => void) => listeners.delete(f),
    };
    vi.stubGlobal("document", doc);
    const press = (key: string, o: Partial<KeyboardEvent> = {}) => {
      const e = { key, defaultPrevented: false, isComposing: false, metaKey: false, ctrlKey: false, altKey: false, ...o, preventDefault: vi.fn() };
      for (const f of [...listeners]) f(e as unknown as KeyboardEvent);
      return e;
    };
    return { doc, listeners, press };
  }

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("from the trigger until landing, a key on the page body goes into the draft quietly, and only then", () => {
    const { listeners, press } = fakeDocument(null);
    draft.set("What pr");
    const heard: string[] = [];
    const off = draft.subscribe(() => heard.push(draft.get().text));
    press("o");
    expect(draft.get().text).toBe("What pr"); // no trip: not caught
    arrivals.start("instant", "ask");
    expect(listeners.size).toBe(1);
    const e = press("o");
    press("t");
    press("x");
    press("Backspace");
    expect(draft.get()).toEqual({ text: "What prot", start: 9, end: 9 });
    expect(e.preventDefault).toHaveBeenCalled();
    expect(heard).toEqual([]); // quiet: no render mid-trip
    press("Enter");
    press("a", { metaKey: true });
    press("a", { isComposing: true });
    expect(draft.get().text).toBe("What prot");
    arrivals.land();
    expect(listeners.size).toBe(0);
    off();
  });

  it("a trip abandoned stops catching too", () => {
    const { listeners } = fakeDocument(null);
    arrivals.start("first", "ask");
    expect(listeners.size).toBe(1);
    arrivals.abandon();
    expect(listeners.size).toBe(0);
  });
});
