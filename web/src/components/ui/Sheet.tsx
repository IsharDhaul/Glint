"use client";

import { animate, AnimatePresence, motion, useIsPresent, useMotionValue, type MotionValue } from "motion/react";
import { useCallback, useEffect, useRef, type PointerEvent as ReactPointerEvent, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";
import { useReducedMotion } from "@/components/ui/motion";
import { rubberband, shouldDismiss } from "@/lib/motion/fling";
import { seconds, SPRING } from "@/lib/motion/tokens";

// Sheets you can throw away (WT-74, docs/design/MOTION.md §2 `sheet`). A sheet tracks the finger
// 1:1 from where it was grabbed, resists past its open edge, and on release either closes or
// settles back, decided by where the fling would come to rest (lib/motion/fling), with the
// finger's speed handed to the spring so there is no seam between dragging and animating.
// Grabbing a sheet mid-animation catches it where it is.

const SPRING_SHEET = { type: "spring", ...SPRING.sheet } as const;

/** A drag starts on the grab area, never on a control inside it. */
const CONTROL = "button, a, input, select, textarea, label, [role='slider'], [role='button']";

/** The offset in px. After an animation to or from "100%" Motion leaves the value as a
 * percentage string ("0%"), which is a share of the panel's own size. */
function px(v: number | string, size: number): number {
  if (typeof v === "number") return v;
  const n = Number.parseFloat(v);
  if (!Number.isFinite(n)) return 0;
  return v.trim().endsWith("%") ? (n / 100) * size : n;
}

/** Velocity over the last ~100 ms of pointer samples, in px/s along the axis. */
function releaseVelocity(samples: { t: number; p: number }[]): number {
  const last = samples.at(-1);
  if (!last) return 0;
  const first = samples.find((s) => last.t - s.t <= 100) ?? last;
  const dt = last.t - first.t;
  return dt > 0 ? ((last.p - first.p) / dt) * 1000 : 0;
}

/**
 * Drag a panel toward its closing edge (down for a bottom sheet, right for the drawer) by a grab
 * area. `value` is the panel's offset in px along the axis (0 = open). Returns the grab area's
 * pointerdown handler. `touchOnly` leaves a mouse free to select text in the grab area.
 */
export function useDragToDismiss({
  value,
  axis,
  panel,
  onDismiss,
  touchOnly = false,
}: {
  value: MotionValue<number>;
  axis: "x" | "y";
  panel: { current: HTMLElement | null };
  /** Called once the drag is let go past the line; the caller closes the sheet. */
  onDismiss: () => void;
  touchOnly?: boolean;
}) {
  const onDismissRef = useRef(onDismiss);
  useEffect(() => {
    onDismissRef.current = onDismiss;
  });

  return (e: ReactPointerEvent<HTMLElement>) => {
    if (e.button !== 0 || (touchOnly && e.pointerType === "mouse")) return;
    if ((e.target as HTMLElement).closest(CONTROL)) return;
    const el = panel.current;
    if (!el) return;
    const grab = e.currentTarget;
    const at = (ev: PointerEvent) => (axis === "y" ? ev.clientY : ev.clientX);
    const size = axis === "y" ? el.offsetHeight : el.offsetWidth;
    // Catch it where it is: stop any animation, and keep the grab offset.
    value.stop();
    const start = at(e.nativeEvent);
    const from = px(value.get() as number | string, size);
    const samples = [{ t: e.timeStamp, p: start }];
    try {
      grab.setPointerCapture(e.pointerId);
    } catch {
      // A pointer the browser no longer tracks: the moves still reach the grab area.
    }

    const move = (ev: PointerEvent) => {
      const raw = from + (at(ev) - start);
      value.set(raw < 0 ? rubberband(raw, size) : raw);
      samples.push({ t: ev.timeStamp, p: at(ev) });
      if (samples.length > 12) samples.shift();
    };
    const end = (ev: PointerEvent) => {
      grab.removeEventListener("pointermove", move);
      grab.removeEventListener("pointerup", end);
      grab.removeEventListener("pointercancel", end);
      const velocity = ev.type === "pointercancel" ? 0 : releaseVelocity(samples);
      if (ev.type !== "pointercancel" && shouldDismiss(px(value.get() as number | string, size), velocity, size)) onDismissRef.current();
      else animate(value, 0, { ...SPRING_SHEET, velocity });
    };
    grab.addEventListener("pointermove", move);
    grab.addEventListener("pointerup", end);
    grab.addEventListener("pointercancel", end);
  };
}

/** The pill at the top of a bottom sheet: it says the sheet can be pulled down. */
export function SheetGrabber() {
  return (
    <div aria-hidden className="flex shrink-0 justify-center pt-2 pb-1">
      <span className="h-1.25 w-9 rounded-full bg-line-strong" />
    </div>
  );
}

/**
 * A modal sheet from the bottom of the screen. It rises on the `sheet` spring and leaves the way
 * it came; reduced motion fades it instead. Pull it down by the grabber or by anything marked
 * `data-sheet-grab` (its header). The caller keeps focus, Esc and the dialog's name: pass the panel
 * ref and the dialog props. Render it whether or not it is open, so it can animate out.
 */
export function BottomSheet({
  open,
  onClose,
  panelRef,
  labelledBy,
  className = "",
  z = "z-30",
  surface = "ground",
  panelProps,
  children,
}: {
  open: boolean;
  onClose: () => void;
  panelRef: RefObject<HTMLDivElement | null>;
  labelledBy: string;
  /** Size and width of the panel (e.g. `h-[90dvh]`, `max-h-[85dvh] max-w-5xl`). */
  className?: string;
  z?: "z-30" | "z-40";
  surface?: "ground" | "paper";
  /** Extra attributes for the panel (data-* hooks for tests). */
  panelProps?: Record<`data-${string}`, string | boolean>;
  children: ReactNode;
}) {
  const reduced = useReducedMotion();
  const y = useMotionValue(0);
  const grab = useDragToDismiss({ value: y, axis: "y", panel: panelRef, onDismiss: onClose });
  if (typeof document === "undefined") return null;
  return createPortal(
    <AnimatePresence>
      {open && <Scrim key="scrim" z={z} onClose={onClose} />}
      {open && (
        <SheetPanel key="panel" panelRef={panelRef} labelledBy={labelledBy} panelProps={panelProps} y={y} reduced={reduced} grab={grab} className={`${z} ${surface === "paper" ? "bg-paper" : "bg-ground"} ${className}`}>
          {children}
        </SheetPanel>
      )}
    </AnimatePresence>,
    document.body,
  );
}

/** The dimmed page behind a sheet; a tap on it closes the sheet. It stops taking taps as it fades out. */
function Scrim({ z, onClose }: { z: string; onClose: () => void }) {
  const present = useIsPresent();
  return (
    <motion.div
      className={`fixed inset-x-0 top-banner bottom-0 ${z} bg-scrim ${present ? "" : "pointer-events-none"}`}
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: seconds("base") }}
      onMouseDown={onClose}
    />
  );
}

/** The panel itself. While it animates out it is no longer the dialog: inert and hidden from
 * assistive tech, so whatever opened next (the drawer, a page) is the only dialog. */
function SheetPanel({
  panelRef,
  labelledBy,
  panelProps,
  y,
  reduced,
  grab,
  className,
  children,
}: {
  panelRef: RefObject<HTMLDivElement | null>;
  labelledBy: string;
  panelProps?: Record<`data-${string}`, string | boolean>;
  y: MotionValue<number>;
  reduced: boolean;
  grab: (e: ReactPointerEvent<HTMLElement>) => void;
  className: string;
  children: ReactNode;
}) {
  const present = useIsPresent();
  const fade = { duration: seconds("base") };
  // The caller's ref follows the open panel: one that is still animating out never takes it back
  // from a panel opened after it.
  const mine = useRef<HTMLDivElement | null>(null);
  const setRef = useCallback(
    (el: HTMLDivElement | null) => {
      if (el) {
        mine.current = el;
        panelRef.current = el;
      } else {
        if (panelRef.current === mine.current) panelRef.current = null;
        mine.current = null;
      }
    },
    [panelRef],
  );
  return (
    <motion.div
      ref={setRef}
      role={present ? "dialog" : undefined}
      aria-modal={present ? "true" : undefined}
      aria-labelledby={labelledBy}
      aria-hidden={present ? undefined : true}
      inert={!present}
      tabIndex={-1}
      {...panelProps}
      style={{ y }}
      initial={reduced ? { opacity: 0 } : { y: "100%" }}
      animate={reduced ? { opacity: 1 } : { y: 0 }}
      exit={reduced ? { opacity: 0 } : { y: "100%" }}
      transition={reduced ? fade : SPRING_SHEET}
      onPointerDown={(e) => {
        if ((e.target as HTMLElement).closest("[data-sheet-grab]")) grab(e);
      }}
      className={`fixed inset-x-0 bottom-0 mx-auto flex w-full flex-col rounded-t-sheet shadow-overlay focus:outline-none ${className}`}
    >
      <div data-sheet-grab className="touch-none">
        <SheetGrabber />
      </div>
      {children}
    </motion.div>
  );
}
