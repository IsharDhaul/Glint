"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import { Menu } from "@/components/ui/Menu";
import { Wordmark } from "@/components/ui/Wordmark";
import { SettingsMenu } from "@/components/PrefsToggles";
import { SKY_CREDIT } from "@/lib/sky";
import { CommandPalette, openPalette } from "./CommandPalette";
import { AsOfLine } from "./AsOfLine";
import { ASK_NEBULA, FOOTER_LINKS, NAV_ALL, NAV_MAIN, type NavEntry } from "./nav";
import { ShortcutsHelp } from "./ShortcutsHelp";

const ITEM = "relative inline-flex h-10 items-center px-3 text-prose transition-colors duration-150 ease-out";
// The current page: ink text and a short copper rule under it (the accent stays a small mark).
const CURRENT = "text-ink after:absolute after:inset-x-3 after:bottom-1 after:h-0.5 after:rounded-full after:bg-brand";
const REST = "text-ink-soft hover:text-ink";

function Entry({ entry, path }: { entry: NavEntry; path: string }) {
  const current = entry.match(path);
  const cls = `${ITEM} ${current ? CURRENT : REST}`;
  if (entry.kind === "search")
    return (
      <button type="button" onClick={openPalette} aria-current={current ? "page" : undefined} aria-haspopup="dialog" className={cls}>
        {entry.label}
      </button>
    );
  return (
    <Link href={entry.href} aria-current={current ? "page" : undefined} className={cls}>
      {entry.label}
    </Link>
  );
}

/**
 * The top bar on every page (DUNE.md, as on the mock canvas): the wordmark, the modules, ⌘K
 * search, Settings and one primary action, "Ask Nebula", which goes home to the prompt. At the
 * top of a page it is see-through and sits over the sky; once the page scrolls it takes the
 * ground colour so text never runs under it. Below xl the modules fold into the Menu, which also
 * lists Settings and Ask Nebula. The as-of line (SPEC §2.11) is in the page under the bar and scrolls away with it.
 */
export function TopBar() {
  const path = usePathname();
  const router = useRouter();
  const [solid, setSolid] = useState(false);
  useEffect(() => {
    const onScroll = () => setSolid(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  const items = [...NAV_ALL, ASK_NEBULA].map((n) => {
    const current = n.match(path);
    return {
      id: n.label,
      label: current ? (
        <span className="font-semibold">
          {n.label}
          <span className="sr-only">, current page</span>
        </span>
      ) : (
        n.label
      ),
      onSelect: () => (n.kind === "link" ? router.push(n.href) : openPalette()),
    };
  });
  return (
    <header className="contents">
      <div
        data-topbar
        data-solid={solid}
        className={`sticky top-banner z-30 flex h-(--header-h) items-center gap-x-3 px-4 transition-colors duration-200 ease-out sm:gap-x-5 sm:px-10 ${solid ? "bg-ground/90 shadow-card backdrop-blur-md" : ""}`}
      >
        <Link href="/" aria-label="Glint, home" className="mr-1 inline-flex items-center pb-1">
          <Wordmark />
        </Link>
        <nav aria-label="Main" className="hidden xl:block">
          <ul className="flex items-center">
            {NAV_MAIN.map((e) => (
              <li key={e.label}>
                <Entry entry={e} path={path} />
              </li>
            ))}
          </ul>
        </nav>
        <div className="ml-auto flex items-center gap-1.5 sm:gap-3">
          <CommandPalette />
          {/* Settings: row density, shortcuts and the Settings page, one menu. On phones it is in
              the tab bar's More (WT-74). */}
          <div className="contents max-md:hidden">
            <SettingsMenu />
          </div>
          {/* Below xl the modules are hidden, so the Menu is the page's navigation landmark; below
              md the tab bar is (components/layout/TabBar). */}
          <nav aria-label="Site menu" className="hidden md:block xl:hidden">
            <Menu label="Menu" variant="band" align="end" items={items} />
          </nav>
          <ShortcutsHelp />
          <Link
            href={ASK_NEBULA.href}
            className="hidden h-10 items-center gap-2 rounded-control bg-brand px-4 text-prose font-semibold text-on-brand transition-colors duration-150 ease-out hover:bg-brand-soft md:inline-flex"
          >
            <Icon name="spark" weight={600} />
            {ASK_NEBULA.label}
          </Link>
        </div>
      </div>
      <div className="relative z-20 flex min-h-(--asof-h) items-center px-4 sm:px-10">
        {/* Shaded, because on most pages this line sits over the sky. ground at 80% keeps
            ink-soft above 4.5:1 even over the brightest star. */}
        <div className="w-fit rounded-control bg-ground/80 px-2 py-0.5 backdrop-blur-sm">
          <AsOfLine />
        </div>
      </div>
    </header>
  );
}

/** The wordmark, the sky's credit, and the reference pages (DUNE.md §6, the mock canvas). */
export function AppFooter() {
  return (
    <footer className="border-t border-line px-4 py-8 sm:px-6">
      <div className="mx-auto flex w-full max-w-290 flex-wrap items-center gap-x-10 gap-y-4">
        <Wordmark size="footer" />
        <p className="min-w-0 flex-1 basis-60 text-meta text-muted">{SKY_CREDIT}</p>
        <ul className="flex flex-wrap gap-x-5 gap-y-1 text-label">
          {FOOTER_LINKS.map((d) => (
            <li key={d.href}>
              <Link href={d.href} className="text-ink-soft underline-offset-2 hover:text-ink hover:underline">
                {d.label}
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </footer>
  );
}
