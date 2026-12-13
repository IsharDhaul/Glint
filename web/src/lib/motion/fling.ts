// Drag to dismiss (WT-74): where a fling would come to rest, and whether that is far enough to
// close. Pure, so the decision is tested without a pointer.

/** Scroll-like deceleration per millisecond: the rate a flicked scroll view slows at. */
export const DECELERATION = 0.998;

/** How far a value moving at `velocity` px/s travels before it stops, decelerating like a flicked
 * scroll view (exponential decay, as UIKit projects a gesture's end; not v²/2a). */
export function projectDistance(velocity: number, deceleration: number = DECELERATION): number {
  return ((velocity / 1000) * deceleration) / (1 - deceleration);
}

/** Close when the projected resting point passes this share of the sheet's size. */
export const DISMISS_SHARE = 0.5;

/**
 * A drag toward the closing edge has ended `offset` px from where the sheet rests, moving at
 * `velocity` px/s (positive toward closing). It closes when its projected resting point is past
 * half the sheet, so a short fast flick closes and a long slow drag that is let go early stays.
 */
export function shouldDismiss(offset: number, velocity: number, size: number): boolean {
  if (size <= 0) return false;
  return offset + projectDistance(velocity) > size * DISMISS_SHARE;
}

/**
 * Past the edge a sheet can't go (dragging an open sheet further open), it follows less and less:
 * progressive resistance, never a hard stop.
 */
export function rubberband(overshoot: number, size: number, constant = 0.55): number {
  if (size <= 0) return 0;
  return (overshoot * size * constant) / (size + constant * Math.abs(overshoot));
}
