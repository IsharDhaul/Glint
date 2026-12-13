"use client";

import { type ReactNode, useId, useState } from "react";
import { Group, Panel, Separator } from "react-resizable-panels";
import { Icon } from "@/components/ui/Icon";
import { useMediaQuery } from "@/lib/useMediaQuery";

/**
 * The agent room's three panes (WT-60, DUNE.md D9): the debates on the left, the session in the
 * middle, the plan and its sources on the right. From 1100 px they sit side by side, each
 * scrolling on its own under the top bar, and the separators resize them (arrow keys too).
 * Narrower, the page is one column: the debates fold behind a button and the side panel follows
 * the session. The switch is CSS only, so nothing jumps when the page hydrates.
 */
export function RoomShell({ list, main, side, count }: { list: ReactNode; main: ReactNode; side?: ReactNode; count: number | null }) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  // One column below 1100 px: the separators are hidden, so the group must not resize. Left on, its
  // document-wide hit test takes touches near the hidden separator and cancels them, so a tap on a
  // phone never focused a field (WT-74).
  const oneColumn = useMediaQuery("(max-width: 1099px)", false);
  const narrow = "max-[1099px]:!flex-none max-[1099px]:!overflow-visible";
  return (
    <div className="min-[1100px]:h-[calc(100dvh-var(--banner-h)-var(--shell-h))]">
      <div className="px-4 pb-2 sm:px-10 min-[1100px]:hidden">
        <button
          type="button"
          aria-expanded={open}
          aria-controls={listId}
          onClick={() => setOpen((o) => !o)}
          className="inline-flex h-ctl items-center gap-2 rounded-control border border-line-strong bg-paper px-3 text-label text-ink-soft hover:border-ink-soft">
          <Icon name={open ? "close" : "grip"} />
          {open ? "Hide debates" : `Debates${count !== null ? ` (${count})` : ""}`}
        </button>
      </div>
      {/* Narrow, the group's own inline overflow:hidden is lifted too, so the decision bar stays docked
          to the window (a sticky element sticks to its nearest clipping ancestor). */}
      <Group orientation="horizontal" disabled={oneColumn} className="h-full max-[1099px]:!block max-[1099px]:!h-auto max-[1099px]:!overflow-visible">
        <Panel id="room-debates" defaultSize={248} minSize={200} maxSize={380} className={`${narrow} ${open ? "" : "max-[1099px]:hidden"}`}>
          <div id={listId} className="h-full overflow-y-auto px-4 pt-2 pb-6 sm:px-10 min-[1100px]:pr-3 min-[1100px]:pl-6">
            {list}
          </div>
        </Panel>
        <RoomSeparator />
        <Panel id="room-session" minSize={420} className={narrow}>
          {main}
        </Panel>
        {side && (
          <>
            <RoomSeparator />
            <Panel id="room-side" defaultSize={320} minSize={260} maxSize={460} className={narrow}>
              <aside aria-label="Plan and sources" className="h-full overflow-y-auto px-4 pt-2 pb-8 sm:px-10 min-[1100px]:pr-6 min-[1100px]:pl-3">
                {side}
              </aside>
            </Panel>
          </>
        )}
      </Group>
    </div>
  );
}

function RoomSeparator() {
  return (
    <Separator className="my-2 w-1 shrink-0 rounded-full bg-line transition-colors duration-150 hover:bg-line-strong focus-visible:bg-hand data-[separator=active]:bg-hand max-[1099px]:hidden" />
  );
}
