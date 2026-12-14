import { describe, expect, it } from "vitest";
import type { components } from "@/lib/api/types";
import { callText, change, direction, lastCloses, latestCall, navLines, rebase, shortDate, STOCK_WINDOW } from "./overview";

type S = components["schemas"];

describe("the stock card", () => {
  const bars = Array.from({ length: 100 }, (_, i) => ({ date: `2026-01-${String((i % 28) + 1).padStart(2, "0")}`, close: 100 + i }));

  it("takes the last window of closes, oldest first", () => {
    const { closes, from, to } = lastCloses(bars);
    expect(closes).toHaveLength(STOCK_WINDOW);
    expect(closes[0]).toBe(100 + 100 - STOCK_WINDOW);
    expect(closes.at(-1)).toBe(199);
    expect([from, to]).toEqual([bars[100 - STOCK_WINDOW]!.date, bars[99]!.date]);
    expect(lastCloses([])).toEqual({ from: null, to: null, closes: [] });
  });

  it("is last over first, less one; nothing with fewer than two closes or a first that isn't positive", () => {
    expect(change([100, 90, 110])).toBeCloseTo(0.1);
    expect(change([100])).toBeNull();
    expect(change([0, 5])).toBeNull();
    expect(change([-1, 5])).toBeNull();
  });

  it("says the direction in words", () => {
    expect([direction(0.01), direction(-0.01), direction(0)]).toEqual(["up", "down", "flat"]);
  });
});

describe("the fund card", () => {
  const point = (nav: number, spy: number | null): S["NavPoint"] => ({ session: "2026-01-02", nav, cash: 0, positions_value: nav, spy_close: spy, drawdown: 0 });

  it("rebases the fund and SPY to their first session", () => {
    expect(rebase([50, 75])).toEqual([1, 1.5]);
    expect(rebase([0, 1])).toBeNull();
    expect(navLines([point(100, 400), point(110, 420)])).toEqual({ fund: [1, 1.1], spy: [1, 1.05] });
  });

  it("drops SPY when a session lacks its close, and draws nothing from one session", () => {
    expect(navLines([point(100, 400), point(110, null)])).toEqual({ fund: [1, 1.1], spy: null });
    expect(navLines([point(100, 400)])).toBeNull();
  });
});

describe("the call card", () => {
  const summary = (id: string, status: S["DebateStatus"], at: string): S["DebateSummary"] => ({ id, ticker: "ADBE", status, created_at: at, kind: "proposal" });

  it("is the newest debate that ended in a call: a decision or no action", () => {
    const list = [summary("a", "awaiting_decision", "2026-12-09T00:00:00Z"), summary("b", "decided", "2026-12-07T00:00:00Z"), summary("c", "no_action", "2026-12-08T00:00:00Z"), summary("d", "blocked", "2026-12-10T00:00:00Z")];
    expect(latestCall(list)?.id).toBe("c");
    expect(latestCall([summary("a", "running", "2026-12-09T00:00:00Z")])).toBeNull();
  });

  const debate = (over: Partial<S["Debate"]>): S["Debate"] => ({ id: "x", ticker: "ADBE", status: "decided", created_at: "2026-12-07T00:00:00Z", kind: "proposal", proposal: {} as S["Proposal"], turns: [], checks: [], decision: null, ...over });
  const decision = (outcome: S["DecisionOutcome"], size: number | null, reason: string | null): S["Decision"] => ({ mode: "human", actor: "pm", outcome, size, reason, exit_triggers: [], created_at: "2026-12-07T01:00:00Z" });

  it("says the decision in a few words, ticker first, with the reason as stored", () => {
    expect(callText(debate({ decision: decision("approve", 0.04, " Margin holds. ") }))).toEqual({ headline: "ADBE · approved at 4.0%", reason: "Margin holds." });
    expect(callText(debate({ decision: decision("resize", 0.02, null) }))).toEqual({ headline: "ADBE · resized to 2.0%", reason: null });
    expect(callText(debate({ decision: decision("reject", 0.04, "Too dear.") })).headline).toBe("ADBE · rejected");
  });

  it("a review's no action is a hold; its reason is the turn's own words", () => {
    const turn = { order: 0, no_action: { reason: "THESIS_INTACT", forced: false, explanation: "Nothing new since the last look." } } as unknown as S["AgentTurn"];
    expect(callText(debate({ status: "no_action", kind: "review", turns: [turn] }))).toEqual({ headline: "ADBE · holds", reason: "Nothing new since the last look." });
    expect(callText(debate({ status: "no_action", turns: [] }))).toEqual({ headline: "ADBE · no trade", reason: null });
  });

  it("dates the call briefly, with the year only when it isn't this one", () => {
    expect(shortDate("2026-12-07T23:00:05Z", 2026)).toBe("Dec 7");
    expect(shortDate("2025-01-31", 2026)).toBe("Jan 31, 2025");
    expect(shortDate("not a date", 2026)).toBe("not a date");
  });
});
