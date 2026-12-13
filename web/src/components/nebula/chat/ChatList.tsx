"use client";

import Link from "next/link";
import { type FormEvent, type KeyboardEvent, useEffect, useId, useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Icon } from "@/components/ui/Icon";
import { ErrorState } from "@/components/ui/States";
import { notify } from "@/components/ui/Toast";
import { ApiError } from "@/lib/api/client";
import { useDeleteConversation, useRenameConversation } from "@/lib/api/hooks";
import { chatsByDay, type Summary } from "@/lib/nebula/chat";
import type { Go } from "./NebulaShell";

const FIELD = "h-ctl w-full rounded-control border border-line-strong bg-well px-3 text-label text-ink placeholder:text-muted";
/** A row's height: the skeleton rows keep it, so the list loading moves nothing. */
const ROW_H = "h-9";

const failed = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);

/**
 * Earlier chats (WT-72 step 2): "New chat", then the chats by day, newest first, the open one
 * marked. Each row is one line, cut with an ellipsis; its menu renames or deletes it. A chat opens
 * by its link (a new tab works too); a plain click changes chat without leaving the page.
 */
export function ChatList({ chats, error, onRetry, current, go }: { chats: Summary[] | undefined; error: unknown; onRetry: () => void; current: string | null; go: Go }) {
  return (
    // Its own view-transition name: a route change inside the shell (a chat to another, the
    // first send) crossfades the page, and the list is cut out of it so it never fades (MOTION.md §8).
    <nav aria-label="Chats" className="space-y-5" style={{ viewTransitionName: "nebula-chats" }}>
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-section font-semibold text-ink">Chats</h2>
        <Link
          href="/nebula"
          aria-current={current === null ? "page" : undefined}
          onClick={(e) => {
            if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
            e.preventDefault();
            go(null);
          }}
          className="ghost -mr-2.5 inline-flex h-8 items-center gap-1.5 px-2.5 text-label text-ink-soft aria-[current=page]:text-ink"
          data-new-chat
        >
          <Icon name="plus" className="text-[0.875rem]" />
          New chat
        </Link>
      </div>
      {error ? (
        <ErrorState source="The list of chats" onRetry={onRetry} />
      ) : !chats ? (
        <div role="status" aria-label="Loading chats" className="space-y-1">
          <span className="block h-4" />
          {[0, 1, 2].map((k) => (
            <span key={k} aria-hidden className={`flex ${ROW_H} items-center px-2.5`}>
              <span className="skeleton block h-3 w-full rounded-control" />
            </span>
          ))}
        </div>
      ) : chats.length === 0 ? (
        <p className="text-label text-muted">None yet. What you ask Nebula is kept here.</p>
      ) : (
        chatsByDay(chats).map((g) => (
          <section key={g.label} aria-label={g.label}>
            <h3 className="text-meta text-muted">{g.label}</h3>
            <ul className="mt-1.5 space-y-0.5">
              {g.items.map((c) => (
                <ChatRow key={c.id} chat={c} here={c.id === current} go={go} />
              ))}
            </ul>
          </section>
        ))
      )}
    </nav>
  );
}

function ChatRow({ chat, here, go }: { chat: Summary; here: boolean; go: Go }) {
  const [dialog, setDialog] = useState<"rename" | "delete" | null>(null);
  const rename = useRenameConversation();
  const del = useDeleteConversation();
  const trigger = useRef<HTMLButtonElement>(null);
  // The dialog unmounts as it closes, so focus is put back by hand: on the row's menu button, or,
  // once the row is gone, on "New chat".
  const closeDialog = (deleted = false) => {
    setDialog(null);
    requestAnimationFrame(() => (deleted ? document.querySelector<HTMLElement>("[data-new-chat]") : trigger.current)?.focus());
  };
  return (
    <li data-chat={chat.id} className={`group relative flex ${ROW_H} items-center rounded-control outline-1 -outline-offset-1 outline-transparent transition-[outline-color,background-color] duration-(--dur-fast) hover:bg-ground/40 hover:outline-line-strong ${here ? "bg-dune ring-1 ring-line-strong" : ""}`}>
      <Link
        href={`/nebula/${encodeURIComponent(chat.id)}`}
        aria-current={here ? "page" : undefined}
        title={chat.title}
        onClick={(e) => {
          if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
          e.preventDefault();
          go(chat.id);
        }}
        className={`relative min-w-0 flex-1 truncate rounded-control py-2 pr-1 pl-2.5 text-label outline-none focus-visible:ring-2 focus-visible:ring-hand ${here ? "font-semibold text-ink" : "text-ink-soft group-hover:text-ink"}`}
      >
        {/* In the row's left padding, so the title never moves when a reply starts or ends. */}
        {chat.status === "working" && <span aria-hidden className="absolute top-1/2 left-0.5 size-1.5 -translate-y-1/2 rounded-full bg-brand" />}
        {chat.title}
        {chat.status === "working" && <span className="sr-only"> (Nebula is answering)</span>}
      </Link>
      <RowMenu
        title={chat.title}
        triggerRef={trigger}
        onRename={() => {
          rename.reset();
          setDialog("rename");
        }}
        onDelete={() => {
          del.reset();
          setDialog("delete");
        }}
      />
      {dialog === "rename" && (
        <RenameDialog
          initial={chat.title}
          pending={rename.isPending}
          error={rename.error ? failed(rename.error, "The chat wasn’t renamed. Try again.") : null}
          onClose={() => closeDialog()}
          onSubmit={(title) => rename.mutate({ id: chat.id, title }, { onSuccess: () => closeDialog() })}
        />
      )}
      {dialog === "delete" && (
        <DeleteDialog
          title={chat.title}
          pending={del.isPending}
          error={del.error ? failed(del.error, "The chat wasn’t deleted. Try again.") : null}
          onClose={() => closeDialog()}
          onConfirm={() =>
            del.mutate(
              { id: chat.id, title: chat.title },
              {
                onSuccess: () => {
                  closeDialog(true);
                  notify("Chat deleted", { description: chat.title });
                  if (here) go(null, "replace");
                },
              },
            )
          }
        />
      )}
    </li>
  );
}

/** A row's menu (the WAI-ARIA menu button): Enter, Space or ↓ opens it on its first item; ↑ ↓ Home
 * End move; Esc closes it and gives focus back. Rename and Delete each open a dialog. */
function RowMenu({ title, triggerRef, onRename, onDelete }: { title: string; triggerRef: React.RefObject<HTMLButtonElement | null>; onRename: () => void; onDelete: () => void }) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const items = useRef<(HTMLButtonElement | null)[]>([]);
  const menuId = useId();
  useEffect(() => {
    if (!open) return;
    items.current[0]?.focus();
    const onDown = (e: MouseEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);
  const close = (refocus = true) => {
    setOpen(false);
    if (refocus) triggerRef.current?.focus();
  };
  const onKey = (e: KeyboardEvent) => {
    const els = items.current.filter((x): x is HTMLButtonElement => x !== null);
    const i = els.indexOf(document.activeElement as HTMLButtonElement);
    const to = (j: number) => els[(j + els.length) % els.length]?.focus();
    if (e.key === "ArrowDown") to(i + 1);
    else if (e.key === "ArrowUp") to(i - 1);
    else if (e.key === "Home") to(0);
    else if (e.key === "End") to(els.length - 1);
    else if (e.key === "Escape") close();
    else if (e.key === "Tab") setOpen(false);
    else return;
    e.preventDefault();
    e.stopPropagation();
  };
  const act = (f: () => void) => () => {
    // The dialog takes focus and gives it back to the menu's button when it closes.
    close();
    f();
  };
  return (
    <div ref={root} className="relative shrink-0">
      <button
        ref={triggerRef}
        type="button"
        aria-label={`Rename or delete “${title}”`}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setOpen(true);
          }
        }}
        className="mr-1 inline-flex size-7 items-center justify-center rounded-control text-muted opacity-0 outline-1 -outline-offset-1 outline-transparent transition-[opacity,outline-color] duration-150 group-hover:opacity-100 hover:text-ink hover:outline-line-strong focus-visible:opacity-100 aria-expanded:opacity-100 pointer-coarse:opacity-100 group-has-[[aria-current=page]]:opacity-100"
      >
        <span aria-hidden className="flex gap-0.5">
          <span className="size-[3px] rounded-full bg-current" />
          <span className="size-[3px] rounded-full bg-current" />
          <span className="size-[3px] rounded-full bg-current" />
        </span>
      </button>
      {open && (
        <div id={menuId} role="menu" aria-label={`“${title}”`} onKeyDown={onKey} className="absolute top-full right-0 z-40 mt-1 w-40 rounded-sheet bg-paper p-1.5 shadow-overlay">
          {[
            ["Rename", onRename],
            ["Delete", onDelete],
          ].map(([label, f], i) => (
            <button
              key={label as string}
              ref={(el) => {
                items.current[i] = el;
              }}
              type="button"
              role="menuitem"
              tabIndex={-1}
              onClick={act(f as () => void)}
              className="flex w-full rounded-in-sheet px-2.5 py-1.5 text-left text-label text-ink-soft hover:bg-dune/50 focus:bg-dune/50 focus:text-ink"
            >
              {label as string}…
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function RenameDialog({ initial, pending, error, onClose, onSubmit }: { initial: string; pending: boolean; error: string | null; onClose: () => void; onSubmit: (title: string) => void }) {
  const [text, setText] = useState(initial);
  const id = useId();
  const t = text.trim();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!pending && t && t !== initial) onSubmit(t);
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Rename this chat" description="Its messages and answers stay as they are.">
      <form onSubmit={submit} className="space-y-3">
        <label htmlFor={id} className="text-label text-ink">
          Title
        </label>
        {/* The field, not the dialog's close button, takes focus, so renaming works by keyboard alone. */}
        <input id={id} value={text} onChange={(e) => setText(e.target.value)} onFocus={(e) => e.currentTarget.select()} maxLength={120} autoComplete="off" autoFocus className={FIELD} />
        {error && (
          <p role="alert" className="text-label text-neg">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={pending || !t || t === initial}>
            Rename
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/** Deleting needs the exact title typed back, as the API does (and as saved screens do). */
function DeleteDialog({ title, pending, error, onClose, onConfirm }: { title: string; pending: boolean; error: string | null; onClose: () => void; onConfirm: () => void }) {
  const [typed, setTyped] = useState("");
  const id = useId();
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Delete this chat?" description={`“${title}” leaves your list and can’t be opened again. Type its title to confirm.`}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (typed === title && !pending) onConfirm();
        }}
        className="space-y-3"
      >
        <label htmlFor={id} className="text-label text-ink">
          Chat title
        </label>
        <input id={id} value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" autoFocus className={FIELD} />
        {error && (
          <p role="alert" className="text-label text-neg">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Keep it</Button>
          <Button type="submit" variant="primary" disabled={typed !== title || pending}>
            Delete chat
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
