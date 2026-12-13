"use client";

import { Toaster, toast } from "sonner";

/**
 * One toast surface (HANDOFF.md §6): "Sent to Research", "Added to watchlist", an export that
 * finished, a budget warning. Mounted once in the app's providers; call `notify` anywhere.
 * Styled with tokens through Sonner's unstyled mode; it announces politely to screen readers.
 */
export function Toasts() {
  return (
    <Toaster
      position="bottom-right"
      // Phones: above the tab bar and the home indicator (WT-74; --tabbar-h is 0 elsewhere).
      mobileOffset={{ bottom: "calc(var(--tabbar-h) + 0.75rem)", left: "0.75rem", right: "0.75rem" }}
      toastOptions={{
        unstyled: true,
        classNames: {
          toast: "flex w-90 items-start gap-3 rounded-panel bg-raised p-4 text-label text-ink-soft shadow-lift",
          title: "font-semibold text-ink",
          description: "text-meta text-muted",
          actionButton: "ml-auto rounded-control bg-brand px-2.5 py-1 font-medium text-on-brand",
        },
      }}
    />
  );
}

export const notify = (title: string, opts?: { description?: string; action?: { label: string; onClick: () => void } }) => toast(title, opts);
