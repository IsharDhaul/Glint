"use client";

import Link from "next/link";
import { useId, useMemo, useRef, type ReactNode } from "react";
import { PriceChart, type PriceSeries } from "@/components/charts/PriceChart";
import { useSkyOpen } from "@/components/sky/useSkyActs";
import { useSkyFocus } from "@/components/sky/useSkyFocus";
import { Icon } from "@/components/ui/Icon";
import { NullValue } from "@/components/ui/NullValue";
import { PageHeader } from "@/components/ui/PageHeader";
import { Reveal } from "@/components/ui/Reveal";
import { Skeleton } from "@/components/ui/Skeleton";
import { EmptyState, ErrorState } from "@/components/ui/States";
import { DateText, Id } from "@/components/ui/Type";
import { Button } from "@/components/ui/Button";
import { useFund, useFundLedger, useFundMandate, useFundNav, useFundPositions, useStartFund } from "@/lib/api/hooks";
import { gauges, gaugeText, type Gauge, type Position } from "@/lib/fund";
import { formatCount, formatDate, formatFrac, formatPp, formatPrice, formatScore, formatUsd } from "@/lib/format";
import type { CellNote } from "@/lib/notes";
import { HoldingThesis } from "@/components/nebula/HoldingThesis";
import { ScorecardPanel } from "@/components/nebula/ScorecardPanel";
import { Ledger } from "./Ledger";

/**
 * A card: it rises as it enters (MOTION.md §5). `primary` is the one card the sky points at
 * (the value chart); the inner box is what is measured, since it holds still inside the reveal.
 */
function Card({ title, note, primary = false, children }: { title: string; note?: ReactNode; primary?: boolean; children: ReactNode }) {
  const id = useId();
  const box = useRef<HTMLDivElement>(null);
  useSkyFocus(box, { rail: false, disabled: !primary }); // no rail outside Home
  return (
    <Reveal as="section" aria-labelledby={id} className="relative hover:z-1 focus-within:z-1">
      <div ref={box} className="space-y-4 rounded-panel border border-line bg-paper p-5 shadow-card">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <h2 id={id} className="font-display text-title font-medium text-ink">
            {title}
          </h2>
          {note && <p className="text-meta text-muted">{note}</p>}
        </div>
        {children}
      </div>
    </Reveal>
  );
}

function Kpi({ label, value, lines }: { label: string; value: ReactNode; lines: ReactNode[] }) {
  const id = useId();
  return (
    <Reveal as="section" aria-labelledby={id} className="relative rounded-panel border border-line bg-paper p-5 shadow-card hover:z-1 focus-within:z-1">
      <h2 id={id} className="text-label text-ink-soft">
        {label}
      </h2>
      <p className="num mt-2 text-figure-xl font-semibold text-ink">{value}</p>
      <ul className="mt-2 space-y-1 text-meta text-ink-soft">
        {lines.map((l, i) => (
          <li key={i}>{l}</li>
        ))}
      </ul>
    </Reveal>
  );
}

/** Up is blue with an up arrow, down is vermilion with a down arrow; the sign is in the number too. */
function Change({ v }: { v: number }) {
  return (
    <span className={v > 0 ? "text-pos" : v < 0 ? "text-neg" : "text-ink"}>
      {v !== 0 && <Icon name={v > 0 ? "arrow-up" : "arrow-down"} className="mr-1" />}
      {formatFrac(v)}
    </span>
  );
}

/** Beta as the API gives it, two decimals: 0.8412 → "0.84" (format.ts's plain two-decimal number). */
const formatBeta = (v: number): string => formatScore(v);

/** One risk figure from `FundSummary`, with its definition in words (principle 2). */
function RiskFigure({ label, value, note, definition }: { label: string; value: string | null; note: CellNote | null | undefined; definition: string }) {
  return (
    <div data-risk={label}>
      <dt className="text-label text-ink-soft">{label}</dt>
      <dd className="num mt-1 text-figure font-semibold text-ink">{value ?? <NullValue note={note} fallbackReason="No value yet." />}</dd>
      {value === null && note?.message && <dd className="mt-1 text-meta text-ink-soft">{note.message}.</dd>}
      <dd className="mt-1 max-w-prose text-meta text-muted">{definition}</dd>
    </div>
  );
}

function GaugeRow({ g }: { g: Gauge }) {
  return (
    <li data-gauge={g.id} data-breached={g.breached}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <p className="text-label text-ink">
          {g.label}
          {g.subject && <span className="text-muted">: {g.subject}</span>}
        </p>
        <p className={`num text-label ${g.breached ? "font-semibold text-neg" : "text-ink-soft"}`}>
          {g.breached && (
            <>
              <Icon name="warning" className="mr-1" />
              Above the limit:{" "}
            </>
          )}
          {gaugeText(g)}
        </p>
      </div>
      <div aria-hidden className="mt-1.5 h-2 overflow-hidden rounded-full bg-well ring-1 ring-line ring-inset">
        <div className={`h-full rounded-full ${g.breached ? "bg-neg" : "bg-ink-soft"}`} style={{ width: `${(g.used ?? 0) * 100}%` }} />
      </div>
    </li>
  );
}

function PositionRow({ p, limit }: { p: Position; limit: number | null }) {
  const gain = p.value !== null ? p.value - p.cost_basis : null;
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-6 gap-y-1 py-3 sm:grid-cols-[9rem_minmax(0,1fr)_7rem_9rem]">
      <div className="min-w-0">
        <Link href={`/screener/${encodeURIComponent(p.ticker)}`} className="num font-semibold text-brand underline-offset-2 hover:underline">
          {p.ticker}
        </Link>
        <p className="truncate text-meta text-muted">{p.sector ?? "Unclassified"}</p>
      </div>
      <div className="order-last col-span-2 sm:order-none sm:col-span-1">
        <div aria-hidden className="h-2 overflow-hidden rounded-full bg-well ring-1 ring-line ring-inset">
          <div className="h-full rounded-full bg-ink-soft" style={{ width: `${Math.min(1, limit && p.weight !== null ? p.weight / limit : 0) * 100}%` }} />
        </div>
        <p className="mt-1 text-meta text-muted">
          {p.weight !== null ? <span className="num text-ink-soft">{formatFrac(p.weight)}</span> : <NullValue note={p.notes?.weight} fallbackReason="No close for this session, so no weight." />} of the fund
          {limit !== null && <>; the bar is full at the {formatFrac(limit)} single-name limit</>}
          {p.frozen && <span className="ml-2 font-semibold text-caution">Frozen: no fresh price</span>}
        </p>
      </div>
      <p className="num text-right text-label font-semibold text-ink sm:text-right">{p.value !== null ? formatUsd(p.value) : <NullValue note={p.notes?.value} fallbackReason="No close for this session." />}</p>
      <p className="num hidden text-right text-meta text-ink-soft sm:block">
        {formatCount(p.quantity)} at {p.close !== null ? formatPrice(p.close) : "—"}
        <span className="block">{gain !== null ? <>{gain >= 0 ? "Up" : "Down"} {formatUsd(Math.abs(gain))} on cost</> : "—"}</span>
      </p>
      {/* Nebula's latest thesis on the name, when a debate states one (WT-69). */}
      <HoldingThesis ticker={p.ticker} />
    </li>
  );
}

/**
 * The fund (HANDOFF.md §3, WT-48): value against SPY, positions, the mandate's limits as gauges,
 * and the ledger. Paper only (principle 14); the page reads and never trades. Figures
 * change only when a close lands (motion rule 2), so nothing here animates on its own.
 */
export function FundPage() {
  const fund = useFund();
  const start = useStartFund();
  const has = Boolean(fund.data?.fund);
  const positions = useFundPositions(has);
  const nav = useFundNav(has);
  const ledger = useFundLedger(has);
  const mandate = useFundMandate(has);

  const f = fund.data?.fund ?? null;
  const s = fund.data?.summary ?? null;
  const limits = mandate.data?.mandate.limits ?? null;
  const series = useMemo<PriceSeries[]>(() => {
    const pts = nav.data?.points ?? [];
    if (pts.length === 0) return [];
    const out: PriceSeries[] = [{ id: "fund", label: "Your fund", points: pts.map((p) => ({ time: p.session, value: p.nav })) }];
    const spy = pts.filter((p) => p.spy_close !== null).map((p) => ({ time: p.session, value: p.spy_close! }));
    if (spy.length === pts.length) out.push({ id: "SPY", label: "SPY", color: "chart-b", points: spy });
    return out;
  }, [nav.data]);
  const held = positions.data?.positions ?? [];
  const gap = s?.return_since_inception != null && s.spy_return_since_inception != null ? s.return_since_inception - s.spy_return_since_inception : null;
  useSkyOpen(); // every figure is on a card; the header's are on the band's own shade

  return (
    <main>
      <PageHeader
        photo="fund"
        title="Your fund"
        lead={
          f ? (
            <>
              {f.name}. Started <DateText iso={f.inception}>{formatDate(f.inception)}</DateText> with {formatUsd(f.starting_capital)}.
            </>
          ) : (
            "A paper fund run inside a written mandate."
          )
        }
        actions={
          <div className="flex flex-wrap gap-2">
            <Link href="/fund/room" className="inline-flex h-ctl items-center rounded-control border border-line-strong bg-paper px-3 text-label text-ink-soft hover:border-ink-soft">
              Agent room
            </Link>
            <Link href="/fund/lessons" className="inline-flex h-ctl items-center rounded-control border border-line-strong bg-paper px-3 text-label text-ink-soft hover:border-ink-soft">
              Lessons
            </Link>
          </div>
        }
      />
      <div className="mx-auto w-full max-w-290 space-y-6 px-4 pb-16 sm:px-10">
        {fund.error ? (
          <ErrorState source="The fund" onRetry={() => void fund.refetch()} />
        ) : !fund.data ? (
          <div role="status" aria-label="Loading the fund" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {[0, 1, 2, 3].map((k) => (
              <Skeleton key={k} shape="block" className="h-36" />
            ))}
          </div>
        ) : !f ? (
          <EmptyState
            title="No fund yet"
            action={
              <Button variant="primary" disabled={start.isPending} onClick={() => start.mutate()}>
                {start.isPending ? "Starting the fund" : "Start the paper fund"}
              </Button>
            }
          >
            A paper fund starts at the build&apos;s last session, all in cash, with the capital and the mandate from the config.
            {start.error && (
              <span role="alert" className="mt-2 block text-neg">
                {start.error instanceof Error ? start.error.message : "The fund wasn't started. Try again."}
              </span>
            )}
          </EmptyState>
        ) : (
          <>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <Kpi
                label="Fund value"
                value={s?.nav != null ? formatUsd(s.nav) : <NullValue note={s?.notes?.nav} fallbackReason="No session processed yet. Run glint fund replay." />}
                lines={[<>At the close of {s?.session ? <DateText iso={s.session}>{formatDate(s.session)}</DateText> : "—"}.</>, "Changes only when a close lands."]}
              />
              <Kpi
                label="Return since the start"
                value={s?.return_since_inception != null ? <Change v={s.return_since_inception} /> : <NullValue note={s?.notes?.return_since_inception} />}
                lines={[
                  <>SPY over the same sessions: <span className="num text-ink">{s?.spy_return_since_inception != null ? formatFrac(s.spy_return_since_inception) : "—"}</span></>,
                  gap !== null ? <>{gap >= 0 ? "Ahead of" : "Behind"} SPY by <span className="num text-ink">{formatPp(Math.abs(gap)).replace("+", "")}</span>. Price only, no dividends.</> : "Price only, no dividends.",
                ]}
              />
              <Kpi
                label="Drawdown"
                value={s?.drawdown != null ? formatFrac(s.drawdown) : <NullValue note={s?.notes?.drawdown} />}
                lines={[limits ? <>The brake stops new buys at <span className="num text-ink">{formatFrac(limits.drawdown_brake)}</span>.</> : "From the fund's highest value so far."]}
              />
              <Kpi
                label="Cash"
                value={s?.cash != null ? formatUsd(s.cash) : <NullValue note={s?.notes?.cash} />}
                lines={[
                  s?.cash_weight != null ? (
                    <>
                      <span className="num text-ink">{formatFrac(s.cash_weight)}</span> of the fund.
                    </>
                  ) : (
                    <>
                      <NullValue note={s?.notes?.cash_weight} /> of the fund.
                    </>
                  ),
                  limits ? <>The mandate keeps at least <span className="num text-ink">{formatFrac(limits.cash_floor)}</span>.</> : "",
                ]}
              />
            </div>

            <Card title="Value against SPY" primary note="Both lines are % change from the fund's first session. Price only.">
              {nav.error ? (
                <ErrorState source="The fund's value history" onRetry={() => void nav.refetch()} />
              ) : !nav.data ? (
                <Skeleton shape="block" className="h-72" />
              ) : series.length === 0 ? (
                <p className="text-label text-ink-soft">No sessions processed yet. Run glint fund replay.</p>
              ) : (series[0]?.points.length ?? 0) < 2 ? (
                <p className="text-label text-ink-soft">One session so far, so there is no line to draw yet. The chart starts when the next close lands.</p>
              ) : (
                <div className="rounded-control bg-well p-2">
                  <PriceChart label={`Fund value${series.length > 1 ? " against SPY, as % change from the first session" : ""}`} series={series} percent height={300} />
                </div>
              )}
            </Card>

            <Card
              title="Risk"
              note={s?.returns_used != null ? <>From <span className="num">{formatCount(s.returns_used)}</span> daily {s.returns_used === 1 ? "return" : "returns"} of the fund&apos;s value. Price only.</> : "From the fund's daily value. Price only."}
            >
              <dl className="grid gap-x-8 gap-y-4 sm:grid-cols-3">
                <RiskFigure
                  label="Volatility"
                  value={s?.volatility != null ? formatFrac(s.volatility) : null}
                  note={s?.notes?.volatility}
                  definition="How much the fund's value swings: the standard deviation of its daily returns, scaled to a year (× √252)."
                />
                <RiskFigure
                  label="Beta against SPY"
                  value={s?.beta != null ? formatBeta(s.beta) : null}
                  note={s?.notes?.beta}
                  definition="How far the fund has moved with SPY: the covariance of their daily returns ÷ the variance of SPY's, over sessions with both. 1 moves with the market; 0 moves on its own."
                />
                <RiskFigure
                  label="Worst drawdown"
                  value={s?.max_drawdown != null ? formatFrac(s.max_drawdown) : null}
                  note={s?.notes?.max_drawdown}
                  definition="The furthest the fund has fallen from its highest value so far, since the start."
                />
              </dl>
            </Card>

            {/* Nebula's record against SPY and its shadow books (WT-69). */}
            <ScorecardPanel />

            <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_24rem]">
              <Card title="Positions" note={positions.data ? `${formatCount(held.length)} held at the close of ${formatDate(positions.data.session)}` : undefined}>
                {positions.error ? (
                  <ErrorState source="Positions" onRetry={() => void positions.refetch()} />
                ) : !positions.data ? (
                  <Skeleton shape="block" className="h-48" />
                ) : held.length === 0 ? (
                  <p className="text-label text-ink-soft">The fund holds only cash. Positions appear after an approved order fills at the next close.</p>
                ) : (
                  <ul aria-label="Positions" className="divide-y divide-line border-t border-line">
                    {[...held].sort((a, b) => (b.weight ?? 0) - (a.weight ?? 0)).map((p) => (
                      <PositionRow key={p.ticker} p={p} limit={limits?.single_name_max ?? null} />
                    ))}
                  </ul>
                )}
              </Card>

              <Card title="Mandate" note={mandate.data ? <>Version <span className="num">{formatCount(mandate.data.mandate.version)}</span>. Limits are enforced in code.</> : undefined}>
                {mandate.error ? (
                  <ErrorState source="The mandate" onRetry={() => void mandate.refetch()} />
                ) : !limits || !positions.data ? (
                  <Skeleton shape="block" className="h-48" />
                ) : (
                  <>
                    <ul aria-label="Limits" className="space-y-4">
                      {gauges(held, s, limits).map((g) => (
                        <GaugeRow key={g.id} g={g} />
                      ))}
                    </ul>
                    <p className="text-meta text-muted">
                      {limits.allow_shorts ? "Shorts allowed." : "No shorts."} An order is at most {formatFrac(limits.order_max_adv_fraction)} of a day&apos;s volume; turnover at most{" "}
                      {formatFrac(limits.daily_turnover_max)} a day. The gauges add up the weights above. The engine checks the mandate when an order is proposed and again when it is
                      decided, so a holding that has grown since it was bought can sit above a limit here.
                    </p>
                  </>
                )}
              </Card>
            </div>

            <Card title="Ledger" note="Every order, fill and change, in order. Records are never edited; corrections are new records.">
              {ledger.error ? (
                <ErrorState source="The fund's ledger" onRetry={() => void ledger.refetch()} />
              ) : !ledger.data ? (
                <Skeleton shape="block" className="h-48" />
              ) : (
                <Ledger events={ledger.data.events} verified={ledger.data.chain_verified} />
              )}
            </Card>
            <p className="text-meta text-muted">
              Fund <Id>{f.id}</Id>, {f.mode === "human" ? "every order needs your approval" : `mode ${f.mode}`}.
            </p>
          </>
        )}
      </div>
    </main>
  );
}
