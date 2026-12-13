"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo } from "react";
import { AddToWatchlist } from "@/components/company/AddToWatchlist";
import { CompanyView, KEY_METRICS } from "@/components/company/CompanyView";
import { Figures } from "@/components/company/Figures";
import { PriceSection } from "@/components/company/PriceSection";
import { RedFlags } from "@/components/company/RedFlags";
import { useSkyOpen } from "@/components/sky/useSkyActs";
import { Icon } from "@/components/ui/Icon";
import { PageHeader } from "@/components/ui/PageHeader";
import { StatusBanner } from "@/components/screener/StatusBanner";
import { useCompany, useMetrics, useSnapshot } from "@/lib/api/hooks";
import { formatCount } from "@/lib/format";
import { keyGaps } from "@/lib/keyGaps";
import { shownName } from "@/lib/names";
import { screenCheck } from "@/lib/screen/check";
import { decodeScreen } from "@/lib/screen/codec";
import { metricMap } from "@/lib/screen/describe";
import { ScreenEngine } from "@/lib/screen/engine";
import { isGroup, type Condition, type Group } from "@/lib/screen/types";

/**
 * Full-page company view (docs/ui-spec.md §4.8). `?s=` carries the screen it was opened from.
 * The build's columns (shared with the screener's cache) give each metric its sector median and
 * percentile, and the red-flag presets this company trips.
 */
export function CompanyPage({ ticker }: { ticker: string }) {
  const params = useSearchParams();
  const router = useRouter();
  const sParam = params.get("s");
  const screen = useMemo(() => decodeScreen(sParam), [sParam]);
  const company = useCompany(ticker, screen);
  const metrics = useMetrics();
  const snapshot = useSnapshot();
  const err = company.error ?? metrics.error;
  useSkyOpen(); // every figure is on a card; the header's price and market cap carry the band's shade

  const defs = useMemo(() => metricMap(metrics.data?.metrics ?? []), [metrics.data]);
  const engine = useMemo(() => (snapshot.data && metrics.data ? new ScreenEngine(snapshot.data, defs) : null), [snapshot.data, metrics.data, defs]);
  const row = company.data && engine ? (engine.store.index.get(company.data.company.cik) ?? null) : null;
  const universe = screen?.universe;
  const stats = useMemo(
    () =>
      engine && row !== null
        ? (metric: string) => ({ median: engine.sectorMedianOf(universe, metric, row), percentile: engine.sectorPercentile(universe, metric, row) })
        : undefined,
    [engine, row, universe],
  );
  const screened = useMemo(() => {
    const ids = new Set<string>();
    const walk = (n: Condition | Group) => (isGroup(n) ? (n.children ?? []).forEach(walk) : ids.add(n.metric));
    (screen?.filters?.children ?? []).forEach(walk);
    for (const f of screen?.rank?.factors ?? []) ids.add(f.metric);
    return ids;
  }, [screen]);

  const c = company.data?.company;
  const gaps = useMemo(() => (company.data ? keyGaps(company.data.metrics, ["market_cap", ...KEY_METRICS], (id) => defs.get(id)?.name ?? id) : []), [company.data, defs]);
  const shown = c ? (c.primary_ticker ?? c.tickers[0] ?? c.cik) : ticker.toUpperCase();
  const check = screen && company.data?.why_passed ? screenCheck(screen, company.data.why_passed) : null;
  const filterName = (n: Condition | Group): string => (isGroup(n) ? [...new Set((n.children ?? []).map(filterName))].join(" or ") : (defs.get(n.metric)?.name ?? n.metric));
  const backHref = screen ? `/screener?s=${sParam}` : "/screener";
  const compareHref = `/screener?${screen ? `s=${sParam}&` : ""}c=${encodeURIComponent(shown)}`;

  const researchHref = `/research/${encodeURIComponent(shown)}`;

  // R opens the research report; C opens the screener with this company pinned for comparison (HANDOFF.md §5, next-step bar).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      if ((e.key !== "c" && e.key !== "r") || e.metaKey || e.ctrlKey || e.altKey || el?.closest("input, textarea, select, [contenteditable], [role=dialog]")) return;
      router.push(e.key === "c" ? compareHref : researchHref);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [router, compareHref, researchHref]);

  return (
    <main className="flex min-h-[calc(100dvh-var(--banner-h)-var(--header-h)-var(--tabbar-h))] flex-col">
      <PageHeader
        compact
        photo="screener"
        crumb={
          <Link href={backHref} className="inline-flex items-center gap-1 text-label text-brand underline underline-offset-2">
            <Icon name="chevron-right" className="rotate-180" />
            Back to {screen ? screen.name : "the screener"}
          </Link>
        }
        title={
          c ? (
            <>
              {/* The ticker in the accent, smaller than the name (the Detail artboard). */}
              <span className="num align-middle text-figure-xl font-semibold text-brand">{shown}</span> {shownName(c)}
            </>
          ) : (
            shown
          )
        }
        lead={c ? [c.sector, c.exchange].filter(Boolean).join(", ") : undefined}
        // Price and market cap sit in the header, at the right of the name. `sky-text` is the
        // band's shade for anything set on the sky (a figure is never straight on it).
        actions={
          company.data && metrics.data ? (
            <div className="sky-text">
              <Figures data={company.data} defs={defs} screen={null} large />
            </div>
          ) : undefined
        }
      />
      <div className="mx-auto w-full max-w-290 flex-1 space-y-6 px-4 pb-10 sm:px-10">
        {err ? (
          <StatusBanner error={err} />
        ) : !company.data || !metrics.data ? (
          <div className="space-y-2" role="status" aria-label="Loading company">
            {Array.from({ length: 8 }, (_, k) => (
              <div key={k} className="h-6 animate-pulse rounded-panel bg-dune" />
            ))}
          </div>
        ) : (
          <>
            {check && check.filters.length > 0 && screen && (
              // The verdict in one line, in the accent when every filter passes (the Detail artboard).
              <p data-verdict className={`max-w-205 font-display text-title font-medium ${check.inUniverse && check.failed.length === 0 ? "text-brand" : "text-ink"}`}>
                {!check.inUniverse
                  ? `Outside the universe of ${screen.name}, so its filters weren't checked.`
                  : check.failed.length === 0
                    ? `Passes all ${formatCount(check.filters.length)} of ${screen.name}'s filters.`
                    : `Passes ${formatCount(check.passedCount)} of ${formatCount(check.filters.length)} in ${screen.name}. Fails ${check.failed.map((f) => filterName(f.node)).join(", ")}.`}
              </p>
            )}
            {gaps.length > 0 && (
              <div role="note" data-testid="key-gaps" className="space-y-1 rounded-panel border border-line bg-paper px-4 py-3 text-label">
                <p className="font-semibold text-ink">Not shown for {shown}, and why</p>
                <ul className="space-y-0.5 text-ink-soft">
                  {gaps.map((g) => (
                    <li key={g.id}>
                      <span className="text-ink">{g.name}</span>, {g.kind === "n/m" ? "not meaningful" : "missing"}: {g.reason}
                    </li>
                  ))}
                </ul>
                <p className="text-meta text-muted">A figure built on one of these can look extreme; each carries its own note below.</p>
              </div>
            )}
            <CompanyView
              data={company.data}
              metrics={metrics.data.metrics}
              screen={screen}
              variant="page"
              header={false}
              stats={stats}
              screened={screened}
              extraFlags={<RedFlags engine={engine} row={row} defs={defs} />}
              afterFlags={<PriceSection ticker={shown} current={company.data.metrics} defs={defs} />}
            />
          </>
        )}
      </div>
      <nav aria-label="Next steps" className="sticky bottom-tabbar z-10 border-t border-line bg-ground/95 backdrop-blur-sm">
        <div className="mx-auto flex w-full max-w-290 flex-wrap items-center gap-2 px-4 py-2.5 sm:px-10 max-md:flex-nowrap max-md:overflow-x-auto max-md:overscroll-x-contain max-md:[scrollbar-width:none] max-md:*:shrink-0">
          <Link href={researchHref} aria-keyshortcuts="r" className="inline-flex h-ctl items-center gap-2 rounded-control bg-brand px-3 text-label font-medium text-on-brand hover:bg-brand/90">
            <span className="max-md:hidden">Open research report</span>
            <span className="md:hidden">Research report</span>
            <kbd aria-hidden className="rounded-control border border-on-brand/40 px-1 text-meta">
              R
            </kbd>
          </Link>
          <Link href={compareHref} aria-keyshortcuts="c" className="inline-flex h-ctl items-center gap-2 rounded-control border border-line-strong bg-paper px-3 text-label text-ink-soft hover:border-ink-soft">
            <span className="max-md:hidden">Compare in the screener</span>
            <span className="md:hidden">Compare</span>
            <kbd aria-hidden className="rounded-control border border-line-strong px-1 text-meta">
              C
            </kbd>
          </Link>
          <AddToWatchlist ticker={shown} />
        </div>
      </nav>
    </main>
  );
}
