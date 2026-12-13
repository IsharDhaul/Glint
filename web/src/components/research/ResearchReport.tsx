"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo } from "react";
import { AddToWatchlist } from "@/components/company/AddToWatchlist";
import { Button } from "@/components/ui/Button";
import { PageHeader } from "@/components/ui/PageHeader";
import { Provenance } from "@/components/ui/Provenance";
import { Reveal } from "@/components/ui/Reveal";
import { Skeleton } from "@/components/ui/Skeleton";
import { EmptyState, ErrorState } from "@/components/ui/States";
import { notify } from "@/components/ui/Toast";
import { DateText, Id } from "@/components/ui/Type";
import { ApiError } from "@/lib/api/client";
import { useCompany, useMakePitch, useMakePlainReport, useMetrics, useResearch } from "@/lib/api/hooks";
import { sourceHref } from "@/lib/company";
import { formatCount, formatDateTimeEt } from "@/lib/format";
import { shownName } from "@/lib/names";
import { type Claim, claimLabel, claimSource, claimValue, isAssumption, metricClaim, type Report, type Section, sectionClaims } from "@/lib/research";
import { useSkyOpen } from "@/components/sky/useSkyActs";
import { RevenueConstellation } from "./RevenueConstellation";
import { GenerateReport } from "./GenerateReport";
import { useGenerateReport } from "./useGenerateReport";
import { ValuationPanel } from "./ValuationPanel";

type Names = ReadonlyMap<string, { name: string }>;
const KEY_FIGURES = ["market_cap", "revenue_growth_yoy", "operating_margin", "pe_ttm"];

/** One figure with what it is and where it came from. An assumption is labelled as a choice (principle 10). */
function ClaimRow({ c, names }: { c: Claim; names: Names }) {
  return (
    <li id={`claim-${c.id}`} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 py-2">
      <span className="text-label text-ink-soft">
        {claimLabel(c, names)}
        {isAssumption(c) && <span className="ml-2 rounded-control bg-caution-wash px-1.5 py-0.5 text-meta text-caution">A choice, not a fact</span>}
      </span>
      <span className="num text-label font-semibold text-ink">{claimValue(c)}</span>
      <span className="col-span-2 text-meta text-muted">
        {claimSource(c, names)}
        {c.accession && (
          <>
            , accession <Id>{c.accession}</Id>
          </>
        )}
      </span>
    </li>
  );
}

// A card over the sky (DUNE.md §3: 86% of the card colour): every figure in the report sits on
// one, so the page's body can be open to the sky (useSkyOpen).
const CARD = "rounded-panel bg-paper-sky shadow-card ring-1 ring-line";

function SectionBlock({ section, report, names }: { section: Section; report: Report; names: Names }) {
  const { figures, history } = sectionClaims(section, report);
  const empty = !section.text && figures.length === 0 && history.length === 0;
  return (
    <section id={section.key} aria-labelledby={`${section.key}-h`} className="scroll-mt-32 space-y-4">
      <h2 id={`${section.key}-h`} className="font-display text-headline font-medium text-ink">
        {section.title}
      </h2>
      {section.text ? (
        // The narrative reads in the body face; the display face is for titles (DUNE.md §4).
        section.text.split(/\n{2,}/).map((para, i) => (
          <p key={i} className="text-report text-ink-soft">
            {para}
          </p>
        ))
      ) : empty ? (
        <p className="text-label text-muted">Nothing in the plain view: this section is narrative, and this report has none.</p>
      ) : null}
      {section.key === "numbers" && <RevenueConstellation ticker={report.ticker} reportBuild={report.build_id} />}
      {/* Each card rises as it enters, tied to scroll (MOTION.md §5); shown at once without the sky or under reduced motion. */}
      {figures.length > 0 && (
        <Reveal>
          <ul aria-label={`${section.title}: figures`} className={`divide-y divide-line px-4 ${CARD}`}>
            {figures.map((c) => (
              <ClaimRow key={c.id} c={c} names={names} />
            ))}
          </ul>
        </Reveal>
      )}
      {section.key === "valuation" && (
        // Raised above the cards after it while the pointer or focus is inside: a reveal is its own
        // stacking layer, and the panel's tooltips would otherwise be drawn under the next card.
        <Reveal className="relative hover:z-1 focus-within:z-1">
          <ValuationPanel ticker={report.ticker} />
        </Reveal>
      )}
      {history.length > 0 && (
        <Reveal className={`space-y-4 p-4 ${CARD}`}>
          {history.map((h) => (
            <div key={h.metric}>
              <h3 className="text-label font-semibold text-ink">{names.get(h.metric)?.name ?? h.metric.replaceAll("_", " ")}, by fiscal year</h3>
              <ol className="mt-1 flex flex-wrap gap-x-5 gap-y-1 text-label">
                {h.points.map((p) => (
                  <li key={p.id} className="num">
                    <span className="text-muted">{(p.period_end ?? "").slice(0, 4)}</span> <span className="font-semibold text-ink">{claimValue(p)}</span>
                  </li>
                ))}
              </ol>
              <p className="mt-1 text-meta text-muted">{claimSource(h.points.at(-1)!, names)}</p>
            </div>
          ))}
        </Reveal>
      )}
    </section>
  );
}

/**
 * The research report (HANDOFF.md §5; the constellation is DUNE.md): contents on the left, a 660px reading column,
 * and the report's sources in the right margin. Every figure is a claim with its source beside
 * it; the narrative, when a report has one, is the model's prose over those claims. Opening the
 * page reads the saved report and never calls a model.
 */
export function ResearchReport({ ticker }: { ticker: string }) {
  const router = useRouter();
  const research = useResearch(ticker);
  const metrics = useMetrics();
  const company = useCompany(ticker);
  const names = useMemo<Names>(() => new Map((metrics.data?.metrics ?? []).map((m) => [m.id, m])), [metrics.data]);
  const report = research.data?.report ?? null;
  const c = company.data?.company;
  const make = useMakePitch();
  const plain = useMakePlainReport(ticker);
  const generate = useGenerateReport(ticker); // above the branches: a report arriving moves the card, not the run
  useSkyOpen(); // every figure below the header sits on a card or a well (e2e/sky.spec.ts checks it)
  // A pitch is made in code from this report's figures and the mandate: no model is called.
  const pitchIt = (direction: "long" | "short") => {
    if (!report || make.isPending) return;
    make.mutate(
      { report_id: report.id, direction },
      {
        onSuccess: (res) => router.push(`/pitches/${encodeURIComponent(res.pitch.id)}`),
        onError: (e) => notify("The pitch wasn't made", { description: e instanceof ApiError ? e.message : undefined }),
      },
    );
  };
  const detail = `/screener/${encodeURIComponent(ticker)}`;

  // D goes back to the detail page (the pair of the detail page's R).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      if (e.key !== "d" || e.metaKey || e.ctrlKey || e.altKey || el?.closest("input, textarea, select, [contenteditable], [role=dialog]")) return;
      router.push(detail);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [router, detail]);

  return (
    <main className="flex min-h-[calc(100dvh-var(--banner-h)-var(--header-h)-var(--tabbar-h))] flex-col">
      <PageHeader
        photo="research"
        crumb={
          <>
            <Link href={detail} className="underline underline-offset-2">
              {ticker}
            </Link>
            {report && <Provenance kind={report.mode === "plain" ? "real" : "illustrative"} detail={report.mode === "plain" ? "figures from the build, no narrative" : "narrative written by Nebula over sourced figures"} />}
          </>
        }
        title={
          <>
            <span className="num">{ticker}</span> {c ? shownName(c) : ""}
          </>
        }
        lead={c ? `Research report. ${[c.sector, c.exchange].filter(Boolean).join(", ")}.` : "Research report."}
      />
      <div className="mx-auto w-full max-w-360 flex-1 px-4 pb-12 sm:px-6">
        {research.error ? (
          <ErrorState source="The research report" onRetry={() => void research.refetch()} />
        ) : !research.data ? (
          <div role="status" aria-label="Loading the report" className="mx-auto max-w-165 space-y-3">
            {[0, 1, 2, 3, 4, 5].map((k) => (
              <Skeleton key={k} shape="line" />
            ))}
          </div>
        ) : !report ? (
          <div className="mx-auto max-w-165">
            <EmptyState
              title={`No research report for ${ticker} yet`}
              action={
                <Button variant="primary" disabled={plain.isPending} onClick={() => plain.mutate()}>
                  {plain.isPending ? "Making the report" : "Make the plain report"}
                </Button>
              }
            >
              The plain report is every figure with its source and no prose. It uses no model and costs nothing. A report Nebula writes costs money, so it has its own button below, with the cost shown first. Opening this page never starts a model.
              {plain.error && (
                <span role="alert" className="mt-2 block text-neg">
                  {plain.error instanceof Error ? plain.error.message : "The report wasn't made. Try again."}
                </span>
              )}
            </EmptyState>
            <div className="mt-6">
              <GenerateReport gen={generate} sections={null} plain={{ onMake: () => plain.mutate(), pending: plain.isPending }} />
            </div>
          </div>
        ) : (
          <div className="grid gap-10 lg:grid-cols-[12rem_minmax(0,41.25rem)] lg:justify-center xl:grid-cols-[12rem_minmax(0,41.25rem)_16rem]">
            <nav aria-label="Contents" className="hidden lg:block">
              <ol className="sticky top-[calc(var(--banner-h)+var(--header-h)+1.5rem)] space-y-0.5 text-label">
                {report.sections.map((s) => (
                  <li key={s.key}>
                    <a href={`#${s.key}`} className="flex min-h-8 items-center rounded-control px-2.5 text-ink-soft hover:bg-dune hover:text-ink">
                      {s.title}
                    </a>
                  </li>
                ))}
              </ol>
            </nav>

            <article className="min-w-0 space-y-12">
              {report.mode === "plain" && (
                <p role="note" className="rounded-panel border border-line bg-paper p-4 text-label text-ink-soft">
                  <span className="font-semibold text-ink">Plain view.</span> {report.plain_reason ?? "This report has figures and sources but no narrative."}
                </p>
              )}
              <GenerateReport gen={generate} sections={report.sections.length} />
              <ul aria-label="Key figures" className={`grid grid-cols-2 gap-x-8 gap-y-5 p-5 sm:grid-cols-4 ${CARD}`}>
                {KEY_FIGURES.map((id) => {
                  const k = metricClaim(report, id);
                  return (
                    <li key={id}>
                      <p className="text-meta text-muted">{names.get(id)?.name ?? id.replaceAll("_", " ")}</p>
                      <p className="num text-figure-xl font-semibold text-ink">{k ? claimValue(k) : <span className="text-muted" title="Not in this report">—</span>}</p>
                      <p className="text-meta text-muted">{k ? claimSource(k, names) : "Not in this report"}</p>
                    </li>
                  );
                })}
              </ul>
              {report.sections.map((s) => (
                <SectionBlock key={s.key} section={s} report={report} names={names} />
              ))}
            </article>

            <aside aria-label="About this report" className="space-y-4 text-meta text-muted xl:pt-1">
              <div className="space-y-2 xl:sticky xl:top-[calc(var(--banner-h)+var(--header-h)+1.5rem)]">
                <p className="text-label font-semibold text-ink">About this report</p>
                <p>
                  {formatCount(report.claims.length)} sourced figures. Written <DateText iso={report.created_at}>{formatDateTimeEt(report.created_at)}</DateText> from build{" "}
                  <Id>{report.build_id}</Id>.
                </p>
                <p>
                  Report <Id>{report.id}</Id>
                  {report.prompt_version && (
                    <>
                      , prompt <Id>{report.prompt_version}</Id>
                    </>
                  )}
                  .
                </p>
                {report.accessions.length > 0 ? (
                  <div>
                    <p className="text-ink-soft">Filings read</p>
                    <ul className="mt-1 space-y-0.5">
                      {report.accessions.map((a) => {
                        const href = sourceHref(`https://www.sec.gov/Archives/edgar/data/${Number(report.cik)}/${a.replaceAll("-", "")}/${a}-index.htm`);
                        return (
                          <li key={a}>
                            {href ? (
                              <a href={href} target="_blank" rel="noreferrer noopener" className="font-code text-brand underline underline-offset-2">
                                {a}
                                <span className="sr-only"> (opens SEC EDGAR in a new tab)</span>
                              </a>
                            ) : (
                              <Id>{a}</Id>
                            )}
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                ) : (
                  <p>No filing accessions recorded for this report (synthetic data has none).</p>
                )}
                <p>Research asks questions; only the fund&apos;s agents decide.</p>
              </div>
            </aside>
          </div>
        )}
      </div>
      <nav aria-label="Next steps" className="sticky bottom-tabbar z-10 border-t border-line bg-ground/95 backdrop-blur-sm">
        <div className="mx-auto flex w-full max-w-360 flex-wrap items-center gap-2 px-4 py-2.5 sm:px-6 max-md:flex-nowrap max-md:overflow-x-auto max-md:overscroll-x-contain max-md:[scrollbar-width:none] max-md:*:shrink-0">
          <Link href={detail} aria-keyshortcuts="d" className="inline-flex h-ctl items-center gap-2 rounded-control border border-line-strong bg-paper px-3 text-label text-ink-soft hover:border-ink-soft">
            Company detail
            <kbd aria-hidden className="rounded-control border border-line-strong px-1 text-meta">
              D
            </kbd>
          </Link>
          <Link href={`/research/${encodeURIComponent(ticker)}/filing`} className="inline-flex h-ctl items-center rounded-control border border-line-strong bg-paper px-3 text-label text-ink-soft hover:border-ink-soft">
            Annual report
          </Link>
          <AddToWatchlist ticker={ticker} />
          {report && (
            <>
              <Button variant="primary" className="ml-auto" disabled={make.isPending} onClick={() => pitchIt("long")}>
                Pitch it long
              </Button>
              <Button disabled={make.isPending} onClick={() => pitchIt("short")}>
                Pitch it short
              </Button>
            </>
          )}
        </div>
      </nav>
    </main>
  );
}
