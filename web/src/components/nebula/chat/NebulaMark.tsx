"use client";

import Image from "next/image";
import { useEffect, useRef, useState } from "react";

/** The graded Southern Ring (web/public/sky/CREDITS.md), Nebula's mark beside "Let's invest". */
export const MARK_SRC = "/sky/mark.jpg";

/**
 * Nebula's mark (WT-75): the Southern Ring Nebula, as Webb saw it in near infrared, graded to the
 * palette and screened onto the ground, where Claude puts its asterisk. It turns slowly and a
 * copper glow behind it breathes; `working` (a message on its way) quickens the breath. The page
 * says the same in words, so the motion carries nothing alone (MOTION.md §1 rule 5). Decoration:
 * hidden from assistive technology.
 */
export function NebulaMark({ size = 44, working = false, className = "" }: { size?: number; working?: boolean; className?: string }) {
  const box = useRef<HTMLSpanElement>(null);
  const [seen, setSeen] = useState(true);
  // Off screen, or in a background tab's hidden page, it waits.
  useEffect(() => {
    const el = box.current;
    if (!el || typeof IntersectionObserver !== "function") return;
    const io = new IntersectionObserver(([e]) => setSeen(Boolean(e?.isIntersecting)));
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return (
    <span
      ref={box}
      aria-hidden
      data-nebula-mark
      data-working={working || undefined}
      data-paused={seen ? undefined : ""}
      className={`nebula-mark relative inline-grid shrink-0 place-items-center ${className}`}
      style={{ width: size, height: size }}
    >
      <span className="nebula-mark-glow absolute -inset-[30%] rounded-full blur-md" />
      <span className="nebula-mark-photo relative size-full overflow-hidden rounded-full">
        <Image src={MARK_SRC} alt="" fill sizes={`${size * 2}px`} priority draggable={false} className="scale-[1.18] object-cover" />
      </span>
    </span>
  );
}
