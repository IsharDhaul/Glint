"use client";

import { useState } from "react";
import { ApiError } from "@/lib/api/client";
import { useMeta } from "@/lib/api/hooks";
import { DateText, Id } from "@/components/ui/Type";
import { Icon } from "@/components/ui/Icon";
import { formatDate, formatDateTimeEt, formatDateEt } from "@/lib/format";

/** SPEC §2.11 freshness line, shown on every page. */
export function AsOfLine() {
  const meta = useMeta();
  const [open, setOpen] = useState(false);
  if (meta.error) {
    const kind = meta.error instanceof ApiError ? meta.error.kind : "http";
    return (
      <p className="text-meta text-caution" role="status">
        {kind === "no_build" ? "No build yet: run glint refresh." : kind === "network" ? "Can't reach the API, so data freshness is unknown." : "Build info didn't load. Reload to try again."}
      </p>
    );
  }
  if (!meta.data) return <p className="text-meta text-ink-soft">Loading build info…</p>;
  const m = meta.data;
  const full = (
    <>
      Filings as of <DateText iso={m.as_of.fundamentals}>{formatDateTimeEt(m.as_of.fundamentals)}</DateText>. Prices at the close of{" "}
      <DateText iso={m.as_of.prices}>{formatDate(m.as_of.prices)}</DateText>. Build <Id>{m.build_id ?? "—"}</Id>, built{" "}
      <DateText iso={m.built_at}>{formatDateTimeEt(m.built_at)}</DateText>.
    </>
  );
  return (
    <>
      <p className="text-meta text-ink-soft max-md:hidden">{full}</p>
      {/* Phones (WT-74): both dates stay on screen in one line; the times and the build open from it. */}
      <details className="group text-meta text-ink-soft md:hidden" onToggle={(e) => setOpen(e.currentTarget.open)}>
        <summary className="flex min-h-7 cursor-pointer list-none items-center gap-1 [&::-webkit-details-marker]:hidden">
          <span>
            Filings <DateText iso={m.as_of.fundamentals}>{formatDateEt(m.as_of.fundamentals)}</DateText> · Prices <DateText iso={m.as_of.prices}>{formatDate(m.as_of.prices)}</DateText> close
          </span>
          <Icon name="chevron-down" className="text-muted transition-transform duration-(--dur-fast) group-open:rotate-180" />
          <span className="sr-only">, show the build</span>
        </summary>
        {/* Rendered only while open, so the page holds the full line once. */}
        {open && <p className="pb-1">{full}</p>}
      </details>
    </>
  );
}
