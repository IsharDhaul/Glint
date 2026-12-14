"use client";

import Link from "next/link";
import { type ReactNode, useId, useSyncExternalStore } from "react";
import { Icon } from "@/components/ui/Icon";
import { Skeleton } from "@/components/ui/Skeleton";
import { DateText } from "@/components/ui/Type";
import { useDebate, useDebates, useFund, useFundNav, usePrices } from "@/lib/api/hooks";
import { formatDate, formatFrac, formatPp, formatUsd } from "@/lib/format";
import { lastCompanyStore } from "@/lib/lastCompany";
import { callText, change, direction, lastCloses, latestCall, navLines, rebase, shortDate } from "@/lib/nebula/overview";

// Three cards above Nebula's new chat (WT-75), shaped like Claude's recent artifacts: a small
// picture on top and one line under it, the name on the left and one figure on the right. The
// stock you last opened, the fund against SPY, and the fund's latest call in the ledger's words.
// Each card is a link to the page it summarises. Figures are closes, the engine's NAV and ratios
// of them computed in code; a missing one is "—" with its reason.

const TONE = { up: "text-pos", down: "text-neg", flat: "text-muted" } as const;
const WORD = { up: "up", down: "down", flat: "flat" } as const;

/** A change with its direction in a glyph and a word as well as colour (colour never says it alone). */
function Move({ v }: { v: number }) {
  const d = direction(v);
  return (
    <span className={`num ${TONE[d]}`}>
      {d !== "flat" && <Icon name={d === "up" ? "caret-up" : "caret-down"} weight={600} className="mr-0.5 align-[-0.125em]" />}
      <span className="sr-only">{WORD[d]} </span>
      {formatFrac(Math.abs(v))}
    </span>
  );
}

/** Lines across the card's picture, each a series rebased to its first value. Decoration: the card's words say it. */
function Lines({ series }: { series: { values: number[]; className: string; dashed?: boolean; fill?: boolean }[] }) {
  const gradient = useId();
  const all = series.flatMap((s) => s.values);
  if (all.length === 0) return null;
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const span = hi - lo || 1;
  const W = 200;
  const H = 64;
  // SVG coordinates, not figures shown: rounded to a tenth to keep the markup short.
  const tenth = (n: number) => Math.round(n * 10) / 10;
  const pts = (v: number[]) => v.map((y, i) => `${tenth((i / Math.max(1, v.length - 1)) * W)},${tenth(H - 4 - ((y - lo) / span) * (H - 8))}`);
  return (
    <svg aria-hidden viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="absolute inset-x-0 bottom-0 h-16 w-full">
      <defs>
        <linearGradient id={gradient} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="currentColor" stopOpacity="0.22" />
          <stop offset="1" stopColor="currentColor" stopOpacity="0" />
        </linearGradient>
      </defs>
      {series.map((s, i) => {
        const p = pts(s.values);
        return (
          <g key={i} className={s.className}>
            {s.fill && <polygon points={`0,${H} ${p.join(" ")} ${W},${H}`} fill={`url(#${gradient})`} />}
            <polyline points={p.join(" ")} fill="none" stroke="currentColor" strokeWidth={1.5} strokeLinejoin="round" strokeDasharray={s.dashed ? "3 3" : undefined} vectorEffect="non-scaling-stroke" />
          </g>
        );
      })}
    </svg>
  );
}

/** One card: a link with a picture on the well and a line under it. */
function Card({ href, label, picture, title, meta, metaTitle }: { href: string; label: string; picture: ReactNode; title: ReactNode; meta?: ReactNode; metaTitle?: string }) {
  return (
    <Link
      href={href}
      aria-label={label}
      // Not fetched ahead: three page loads the moment the new chat lands would land in the
      // arrival (MOTION.md §9a), and these are a glance, not the next step. Hover still fetches.
      prefetch={false}
      className="group block w-[72%] shrink-0 snap-start overflow-hidden rounded-[12px] bg-raised-sky ring-1 ring-line transition-[box-shadow] duration-(--dur-fast) hover:ring-line-strong sm:w-auto"
    >
      <div className="relative h-24 overflow-hidden bg-well/70 px-3.5 pt-3">{picture}</div>
      <div className="flex items-baseline justify-between gap-3 px-3.5 py-2.5">
        <span className="min-w-0 truncate text-prose text-ink">{title}</span>
        {meta !== undefined && (
          <span title={metaTitle} className="shrink-0 text-label text-muted">
            {meta}
          </span>
        )}
      </div>
    </Link>
  );
}

/** The card while its data loads: the same box, so nothing moves when it arrives. */
function Loading({ label }: { label: string }) {
  return (
    <div role="status" aria-label={`Loading ${label}`} className="w-[72%] shrink-0 snap-start overflow-hidden rounded-[12px] bg-raised-sky ring-1 ring-line sm:w-auto">
      <div className="h-24 bg-well/70 px-3.5 pt-3">
        <Skeleton shape="line" width="60%" />
      </div>
      <div className="px-3.5 py-3">
        <Skeleton shape="line" width="45%" />
      </div>
    </div>
  );
}

/** A quiet sentence in the picture: what is missing, or where to start. */
const Note = ({ children }: { children: ReactNode }) => <p className="text-label text-muted">{children}</p>;

function StockCard() {
  const last = useSyncExternalStore(lastCompanyStore.subscribe, lastCompanyStore.get, lastCompanyStore.server);
  const prices = usePrices(last?.ticker ?? null);
  if (!last) return <Card href="/screener" label="No stock viewed yet. Open the screener." picture={<Note>No stock viewed yet.</Note>} title="Open the screener" />;
  const href = `/screener/${encodeURIComponent(last.ticker)}`;
  if (prices.isPending) return <Loading label={`${last.ticker}'s prices`} />;
  const { to, closes } = lastCloses(prices.data?.bars ?? []);
  const v = change(closes);
  const why = prices.error ? "Prices didn't load." : closes.length < 2 ? "Fewer than two closes in this build." : "The first close isn't positive.";
  const meta = v === null ? "—" : <Move v={v} />;
  const metaTitle =
    v === null ? why : `Change from the first to the last close of the last ${closes.length} sessions, to ${formatDate(to)}. Prices are end of day, a labelled second tier.`;
  const d = v === null ? "flat" : direction(v);
  const lines = rebase(closes);
  return (
    <Card
      href={href}
      label={`Last viewed: ${last.ticker}, ${last.name}. ${v === null ? `Change: missing. ${why}` : `${WORD[d]} ${formatFrac(Math.abs(v))} over ${closes.length} sessions.`}`}
      picture={
        <>
          <p className="truncate text-meta text-muted">{last.name}</p>
          {lines && lines.length > 1 ? <Lines series={[{ values: lines, className: TONE[d], fill: true }]} /> : <Note>{why}</Note>}
        </>
      }
      title={last.ticker}
      meta={meta}
      metaTitle={metaTitle}
    />
  );
}

function FundCard() {
  const fund = useFund();
  const has = Boolean(fund.data?.fund);
  const nav = useFundNav(has);
  if (fund.isPending) return <Loading label="the fund" />;
  if (fund.error) return <Card href="/fund" label="The fund didn't load. Open the fund." picture={<Note>The fund didn&apos;t load.</Note>} title="Your fund" meta="—" />;
  if (!has) return <Card href="/fund" label="No fund yet. Open the fund to start one." picture={<Note>No fund yet.</Note>} title="Start the paper fund" />;
  const s = fund.data?.summary ?? null;
  const r = s?.return_since_inception ?? null;
  const spy = s?.spy_return_since_inception ?? null;
  const lines = nav.data ? navLines(nav.data.points) : null;
  const d = r === null ? "flat" : direction(r);
  const vsSpy = r !== null && spy !== null ? `${formatPp(r - spy)} against SPY` : "SPY's return isn't known";
  return (
    <Card
      href="/fund"
      label={`Your fund: ${s?.nav != null ? formatUsd(s.nav) : "value missing"}, ${r === null ? "return missing" : `${WORD[d]} ${formatFrac(Math.abs(r))} since the start`}. Open the fund.`}
      picture={
        <>
          <p className="text-meta text-muted">
            {s?.nav != null ? <span className="num text-ink-soft">{formatUsd(s.nav)}</span> : "—"}
            {s?.session && (
              <>
                {" · "}
                <DateText iso={s.session}>{formatDate(s.session)}</DateText>
              </>
            )}
          </p>
          {lines ? (
            <Lines series={[...(lines.spy ? [{ values: lines.spy, className: "text-chart-b", dashed: true }] : []), { values: lines.fund, className: TONE[d], fill: true }]} />
          ) : nav.isPending ? null : (
            <Note>No closes processed yet.</Note>
          )}
        </>
      }
      title="Your fund"
      meta={r === null ? "—" : <Move v={r} />}
      metaTitle={r === null ? "No session processed yet." : `Since the start, price return only; ${vsSpy}.${lines?.spy ? " Dashed: SPY." : ""}`}
    />
  );
}

function CallBody({ id }: { id: string }) {
  const debate = useDebate(id);
  if (debate.isPending) return <Loading label="the latest call" />;
  const href = `/fund/room/${encodeURIComponent(id)}`;
  if (!debate.data) return <Card href={href} label="The latest call didn't load. Open it in the agent room." picture={<Note>The latest call didn&apos;t load.</Note>} title="Latest call" meta="—" />;
  const d = debate.data.debate;
  const { headline, reason } = callText(d);
  const at = d.decision?.created_at ?? d.created_at;
  return (
    <Card
      href={href}
      label={`Nebula's latest call: ${headline}, ${formatDate(at)}. ${reason ?? "No reason was stored."} Open it in the agent room.`}
      picture={
        <>
          <p className="text-meta text-muted">Nebula&apos;s latest call</p>
          {/* The ledger's words, cut like a page seen small; the room has them whole. */}
          <p className="mt-1 line-clamp-3 text-label text-ink-soft">{reason ?? "No reason was stored with this call."}</p>
        </>
      }
      title={headline}
      meta={<DateText iso={at}>{shortDate(at, new Date().getFullYear())}</DateText>}
    />
  );
}

function CallCard() {
  const debates = useDebates();
  if (debates.isPending) return <Loading label="the latest call" />;
  if (debates.error) return <Card href="/fund/room" label="The agent room didn't load. Open it." picture={<Note>The agent room didn&apos;t load.</Note>} title="Latest call" meta="—" />;
  const latest = latestCall(debates.data?.debates ?? []);
  if (!latest) return <Card href="/fund/room" label="No call yet. Open the agent room." picture={<Note>No call yet.</Note>} title="Open the agent room" />;
  return <CallBody id={latest.id} />;
}

/** The three cards: three across from 40rem, a row you swipe below it. */
export function Overview() {
  return (
    <section aria-label="Overview" className="w-full">
      <div className="-mx-4 flex snap-x snap-mandatory scroll-px-4 gap-3 overflow-x-auto px-4 pt-1 pb-2 sm:mx-0 sm:scroll-px-0 sm:grid sm:grid-cols-3 sm:overflow-visible sm:px-0">
        <StockCard />
        <FundCard />
        <CallCard />
      </div>
    </section>
  );
}
