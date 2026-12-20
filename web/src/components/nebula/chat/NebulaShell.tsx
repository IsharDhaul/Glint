"use client";

import { ASK_NEBULA } from "@/components/layout/nav";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useId, useState } from "react";
import { Group, Panel, Separator } from "react-resizable-panels";
import { Icon } from "@/components/ui/Icon";
import { useMediaQuery } from "@/lib/useMediaQuery";
import { useConversations } from "@/lib/api/hooks";
import { COMPOSER_ID } from "@/lib/nebula/draft";
import { ChatList } from "./ChatList";
import { ChatSession } from "./Session";

/** The chat a path opens: `/nebula/<id>`, or null for a new chat at `/nebula`. */
export function chatIdFrom(path: string | null): string | null {
  const m = path?.match(/^\/nebula\/([^/?#]+)/);
  return m ? decodeURIComponent(m[1]!) : null;
}

export type Go = (id: string | null, how?: "push" | "replace") => void;

/**
 * Nebula's page (WT-72 step 1, CHAT.md): the chat list and the session, two panes under the top
 * bar, each scrolling on its own. The list is 280 px and resizable, as the agent room's is
 * (`RoomShell`); below 1100 px it folds behind a button. The shell is the layout of `/nebula` and
 * `/nebula/<id>`, and moving between chats only changes the URL (`history.pushState`), so the list
 * never remounts and the route crossfade never fades it (docs/decisions/WT-72.md).
 */
export function NebulaShell() {
  const path = usePathname();
  const id = chatIdFrom(path);
  const list = useConversations();
  const [open, setOpen] = useState(false);
  const listId = useId();
  const go = useCallback<Go>((next, how = "push") => {
    const url = next ? `/nebula/${encodeURIComponent(next)}` : "/nebula";
    setOpen(false);
    if (window.location.pathname === url) return;
    if (how === "replace") window.history.replaceState(null, "", url);
    else window.history.pushState(null, "", url);
  }, []);
  // "Ask Nebula" (the top bar) and "New chat" open /nebula and put the caret in the composer, also
  // when the page is already open (step 11). In the capture phase, before the link's own handler,
  // so the change is the shell's (no route change, no crossfade).
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      const a = (e.target as Element | null)?.closest?.("a[href='/nebula']");
      if (!a || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
      e.preventDefault();
      go(null);
      // Not on a touch screen (WT-74): the tab bar's Nebula opens a new chat, and a tap on the
      // box brings up the keyboard (Session's own focus rule says why).
      if (!matchMedia("(pointer: coarse)").matches) requestAnimationFrame(() => document.getElementById(COMPOSER_ID)?.focus());
    };
    // The narrow menu's "Ask Nebula" is a menu item that routes; on /nebula already, nothing
    // re-renders, and the menu puts focus back on its button as it closes. Focus the composer
    // after that. (Enter and Space on a menu item are clicks too.)
    const onItem = (e: MouseEvent) => {
      const item = (e.target as Element | null)?.closest?.('[role="menuitem"]');
      if (item?.textContent?.trim().startsWith(ASK_NEBULA.label)) requestAnimationFrame(() => document.getElementById(COMPOSER_ID)?.focus());
    };
    document.addEventListener("click", onClick, true);
    document.addEventListener("click", onItem);
    return () => {
      document.removeEventListener("click", onClick, true);
      document.removeEventListener("click", onItem);
    };
  }, [go]);
  // One column below 1100 px: the separators are hidden, so the group must not resize. Left on, its
  // document-wide hit test takes touches near the hidden separator and cancels them, so a tap on a
  // phone never focused a field (WT-74).
  const oneColumn = useMediaQuery("(max-width: 1099px)", false);
  const narrow = "max-[1099px]:!flex-none max-[1099px]:!overflow-visible";
  const count = list.data?.conversations.length ?? null;
  return (
    <main className="min-[1100px]:h-[calc(100dvh-var(--banner-h)-var(--shell-h))]">
      <div className="px-4 pb-2 sm:px-10 min-[1100px]:hidden">
        <button
          type="button"
          aria-expanded={open}
          aria-controls={listId}
          onClick={() => setOpen((o) => !o)}
          className="inline-flex h-ctl items-center gap-2 rounded-control border border-line-strong bg-paper px-3 text-label text-ink-soft hover:border-ink-soft"
        >
          <Icon name={open ? "close" : "grip"} />
          {open ? "Hide chats" : `Chats${count !== null ? ` (${count})` : ""}`}
        </button>
      </div>
      <Group orientation="horizontal" disabled={oneColumn} className="h-full max-[1099px]:!block max-[1099px]:!h-auto max-[1099px]:!overflow-visible">
        <Panel id="nebula-chats" defaultSize={280} minSize={220} maxSize={400} className={`${narrow} ${open ? "" : "max-[1099px]:hidden"}`}>
          <div id={listId} className="h-full overflow-y-auto px-4 pt-2 pb-6 sm:px-10 min-[1100px]:pr-3 min-[1100px]:pl-6">
            <ChatList chats={list.data?.conversations} error={list.error} onRetry={() => void list.refetch()} current={id} go={go} />
          </div>
        </Panel>
        <Separator className="my-2 w-1 shrink-0 rounded-full bg-line transition-colors duration-150 hover:bg-line-strong focus-visible:bg-hand data-[separator=active]:bg-hand max-[1099px]:hidden" />
        <Panel id="nebula-session" minSize={420} className={narrow}>
          <ChatSession id={id} go={go} />
        </Panel>
      </Group>
    </main>
  );
}

/** The composer's text box, which "Ask Nebula" focuses (the id is the draft's: the arrival finds the box by it). */
export { COMPOSER_ID };
