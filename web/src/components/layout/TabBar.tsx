"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { Icon, type IconName } from "@/components/ui/Icon";
import { BottomSheet } from "@/components/ui/Sheet";
import { openPalette } from "./CommandPalette";
import { NAV_ALL, type NavEntry } from "./nav";

// The phone's tab bar (WT-74): the four places people go most, and More for the rest, at the
// bottom where a thumb reaches. Below 48rem only; from there up the top bar and its Menu are the
// navigation. A translucent layer the page scrolls under, padded above the home indicator. It
// steps aside while the keyboard is up (globals.css, the same rule that zeroes --tabbar-h).

const under =
  (...prefixes: string[]) =>
  (path: string) =>
    prefixes.some((p) => path === p || path.startsWith(`${p}/`));

const TABS: { label: string; href: string; icon: IconName; match: (path: string) => boolean }[] = [
  { label: "Home", href: "/", icon: "home", match: (p) => p === "/" },
  { label: "Screener", href: "/screener", icon: "rows", match: under("/screener") },
  { label: "Nebula", href: "/nebula", icon: "spark", match: under("/nebula") },
  { label: "Fund", href: "/fund", icon: "chart", match: under("/fund") },
];

/** What More lists: every other entry of the site menu, Settings last. */
const MORE: NavEntry[] = NAV_ALL.filter((e) => !TABS.some((t) => e.kind === "link" && t.href === e.href));

const TAB =
  "press flex min-w-0 flex-1 flex-col items-center justify-center gap-0.5 pt-1.5 text-[0.6875rem] leading-none font-medium transition-[color,scale] duration-(--dur-instant) ease-out active:scale-[0.94]";

export function TabBar() {
  const path = usePathname();
  const [more, setMore] = useState(false);
  const moreCurrent = !TABS.some((t) => t.match(path)) && MORE.some((e) => e.match(path));
  // A route change closes More (a link in it was followed).
  const [lastPath, setLastPath] = useState(path);
  if (path !== lastPath) {
    setLastPath(path);
    setMore(false);
  }
  return (
    <>
      <nav aria-label="Tabs" className="tabbar fixed inset-x-0 bottom-0 z-20 border-t border-line bg-ground/85 pb-[env(safe-area-inset-bottom,0px)] backdrop-blur-xl backdrop-saturate-150 md:hidden">
        <ul className="flex h-14 items-stretch px-1">
          {TABS.map((t) => {
            const current = t.match(path);
            return (
              <li key={t.href} className="flex flex-1">
                <Link href={t.href} aria-current={current ? "page" : undefined} className={`${TAB} ${current ? "text-brand" : "text-muted"}`}>
                  <Icon name={t.icon} weight={current ? 600 : 500} className={`text-[1.375rem] ${t.icon === "spark" && current ? "fill-current" : ""}`} />
                  {t.label}
                </Link>
              </li>
            );
          })}
          <li className="flex flex-1">
            <button type="button" onClick={() => setMore(true)} aria-haspopup="dialog" aria-expanded={more} aria-current={moreCurrent ? "page" : undefined} className={`${TAB} ${moreCurrent ? "text-brand" : "text-muted"}`}>
              <Icon name="more" weight={600} className="text-[1.375rem]" />
              More
            </button>
          </li>
        </ul>
      </nav>
      <MoreSheet open={more} onClose={() => setMore(false)} path={path} />
    </>
  );
}

const ROW = "flex h-touch w-full items-center justify-between rounded-control px-3 text-prose transition-colors duration-(--dur-instant) active:bg-dune";

function MoreSheet({ open, onClose, path }: { open: boolean; onClose: () => void; path: string }) {
  const titleId = useId();
  const panel = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  });
  useEffect(() => {
    if (!open) return;
    const opener = document.activeElement as HTMLElement | null;
    panel.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onCloseRef.current();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      opener?.focus();
    };
  }, [open]);

  return (
    <BottomSheet open={open} onClose={onClose} panelRef={panel} labelledBy={titleId} className="pb-[max(0.75rem,env(safe-area-inset-bottom))]">
      <h2 id={titleId} data-sheet-grab className="touch-none px-5 pt-1 pb-2 text-section font-semibold text-ink">
        More
      </h2>
      <ul className="px-2">
        {MORE.map((e) => {
          const current = e.match(path);
          const cls = `${ROW} ${current ? "text-ink" : "text-ink-soft"}`;
          const mark = current ? <span className="size-1.5 rounded-full bg-brand" aria-hidden /> : <Icon name="chevron-right" className="text-muted" />;
          return (
            <li key={e.label}>
              {e.kind === "search" ? (
                <button
                  type="button"
                  aria-haspopup="dialog"
                  aria-current={current ? "page" : undefined}
                  className={cls}
                  onClick={() => {
                    onClose();
                    openPalette();
                  }}
                >
                  {e.label}
                  {mark}
                </button>
              ) : (
                <Link href={e.href} aria-current={current ? "page" : undefined} className={cls} onClick={onClose}>
                  {e.label}
                  {mark}
                </Link>
              )}
            </li>
          );
        })}
      </ul>
    </BottomSheet>
  );
}
