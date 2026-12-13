// The three cards above Nebula's new chat (WT-75): the stock last viewed, the fund, and the fund's
// latest call. Pure: what each card shows, worked out from the API's own answers. Every figure is
// a close, the engine's NAV or a ratio of them computed here (principle 4); every word on the call
// card is the ledger's.

import type { components } from "@/lib/api/types";
import { formatFrac } from "@/lib/format";

type S = components["schemas"];

/** About three months of sessions: the stock card's window. A view, not a threshold. */
export const STOCK_WINDOW = 63;

/** The last `n` closes, oldest first. */
export function lastCloses(bars: readonly { date: string; close: number }[], n = STOCK_WINDOW): { from: string | null; to: string | null; closes: number[] } {
  const tail = bars.slice(-n);
  return { from: tail[0]?.date ?? null, to: tail.at(-1)?.date ?? null, closes: tail.map((b) => b.close) };
}

/** Last ÷ first − 1, or null with fewer than two values or a first value that isn't positive. */
export function change(values: readonly number[]): number | null {
  if (values.length < 2) return null;
  const first = values[0]!;
  const last = values.at(-1)!;
  return first > 0 ? last / first - 1 : null;
}

/** Each value ÷ the first, so two series start together (null when the first isn't positive). */
export function rebase(values: readonly number[]): number[] | null {
  const first = values[0];
  return first !== undefined && first > 0 ? values.map((v) => v / first) : null;
}

/** The fund against SPY, both rebased to their first session. SPY only when every session has its close. */
export function navLines(points: readonly S["NavPoint"][]): { fund: number[]; spy: number[] | null } | null {
  const fund = rebase(points.map((p) => p.nav));
  if (!fund || fund.length < 2) return null;
  const closes = points.map((p) => p.spy_close);
  const spy = closes.every((c): c is number => c !== null) ? rebase(closes) : null;
  return { fund, spy };
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "Dec 7" from an ISO date or time (its own calendar date, no time zone moved); the year only when it isn't `thisYear`. */
export function shortDate(iso: string, thisYear: number): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return iso;
  const [, y, mo, d] = m;
  const text = `${MONTHS[Number(mo) - 1]} ${Number(d)}`;
  return Number(y) === thisYear ? text : `${text}, ${y}`;
}

/** Up, down or flat, in words as well as colour. */
export function direction(v: number): "up" | "down" | "flat" {
  return v > 0 ? "up" : v < 0 ? "down" : "flat";
}

/** The statuses that end a debate with a call: a decision, or no action (a hold, in a review). */
const CALLED: ReadonlySet<S["DebateStatus"]> = new Set(["decided", "no_action"]);

/** The newest debate that ended in a call. */
export function latestCall(debates: readonly S["DebateSummary"][]): S["DebateSummary"] | null {
  let best: S["DebateSummary"] | null = null;
  for (const d of debates) if (CALLED.has(d.status) && (best === null || d.created_at > best.created_at)) best = d;
  return best;
}

/** The call in a few words, and its reason as the ledger stored it (null when none was given). */
export function callText(d: S["Debate"]): { headline: string; reason: string | null } {
  if (d.status === "no_action") {
    const turn = [...d.turns].sort((a, b) => b.order - a.order).find((t) => t.no_action);
    const why = turn?.no_action?.explanation?.trim() || null;
    return { headline: `${d.ticker} · ${d.kind === "review" ? "holds" : "no trade"}`, reason: why };
  }
  const dec = d.decision;
  if (!dec) return { headline: d.ticker, reason: null };
  const size = dec.size !== null ? formatFrac(dec.size) : null;
  const headline =
    dec.outcome === "reject" ? `${d.ticker} · rejected` : dec.outcome === "resize" ? `${d.ticker} · resized${size ? ` to ${size}` : ""}` : `${d.ticker} · approved${size ? ` at ${size}` : ""}`;
  return { headline, reason: dec.reason?.trim() || null };
}
