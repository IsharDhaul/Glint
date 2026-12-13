// The lessons queue's pure part (WT-67, NEBULA.md N6): which actions a lesson allows, the words
// for its state and its cited decisions, and what the confirm says. Nothing here computes a
// figure or a status: both come from the engine (`GET /api/fund/lessons`), which reads a lesson's
// status from its events on the fund's clock.

import type { components } from "@/lib/api/types";
import { formatCount, formatDate } from "@/lib/format";

type S = components["schemas"];
export type LessonsResponse = S["LessonsResponse"];
export type Lesson = S["Lesson"];
export type LessonDecision = S["LessonDecision"];
export type LessonStatus = S["LessonStatus"];
export type Reflection = S["Reflection"];

export type LessonAction = "approve" | "retire";

/**
 * What a person can do with a lesson in each state. A proposed lesson can be approved or retired;
 * an active one retired, or approved again (its days start afresh); an expired one approved again
 * or retired; a retired one stays retired.
 */
export function actionsFor(status: LessonStatus): LessonAction[] {
  switch (status) {
    case "proposed":
      return ["approve", "retire"];
    case "active":
      return ["retire"];
    case "expired":
      return ["approve", "retire"];
    case "retired":
      return [];
  }
}

/** "Approve" for a first approval, "Approve again" for an expired lesson. */
export function actionLabel(action: LessonAction, status: LessonStatus): string {
  if (action === "retire") return "Retire";
  return status === "expired" ? "Approve again" : "Approve";
}

/** The confirm dialog's title and what it says will happen. */
export function confirmWords(action: LessonAction, expiryDays: number | null | undefined): { title: string; body: string; button: string } {
  if (action === "approve") {
    const days = expiryDays == null ? "until config sets lessons.expiry_days" : `for ${formatCount(expiryDays)} days`;
    return {
      title: "Approve this lesson?",
      body: `It goes into the analyst's and the portfolio manager's inputs ${days}, as advice they weigh. It never changes a limit: the mandate stays as it is.`,
      button: "Approve the lesson",
    };
  }
  return {
    title: "Retire this lesson?",
    body: "It leaves every prompt from the next debate on, and it can't be approved again. The record keeps it.",
    button: "Retire the lesson",
  };
}

/** A lesson's state in words: "Active until 3 Mar 2027, 90 days left", "Proposed 3 Dec 2026". */
export function stateWords(l: Lesson): string {
  switch (l.status) {
    case "active": {
      const left = l.days_left == null ? "" : `, ${formatCount(l.days_left)} ${l.days_left === 1 ? "day" : "days"} left`;
      return `Active until ${formatDate(l.expires_on)}${left}`;
    }
    case "proposed":
      return `Proposed ${formatDate(l.proposed_at)}, waiting for you`;
    case "expired": {
      const approved = [...l.events].reverse().find((e) => e.kind === "approved");
      return approved?.expires_on ? `Expired ${formatDate(approved.expires_on)}` : "Expired";
    }
    case "retired": {
      const retired = l.events.find((e) => e.kind === "retired");
      return retired ? `Retired ${formatDate(retired.created_at)}` : "Retired";
    }
  }
}

/** A cited decision in words: "ADBE · buy · 1 Jul 2026". */
export function decisionWords(d: LessonDecision): string {
  return [d.ticker, d.action, d.session ? formatDate(d.session) : null].filter(Boolean).join(" · ");
}

/** "Ledger #12", or null when the decision has no ledger event on record. */
export function ledgerWords(d: LessonDecision): string | null {
  return d.ledger_seq == null ? null : `Ledger #${formatCount(d.ledger_seq)}`;
}

/** Where a cited decision's link goes: its debate in the agent room, which shows the decision. */
export function decisionHref(d: LessonDecision): string {
  return `/fund/room/${encodeURIComponent(d.debate_id)}`;
}

/** The last reflection in a line: "Last reflection 3 Dec 2026 (live): read 5 matured decisions…". */
export function reflectionWords(r: Reflection | null | undefined): string | null {
  if (!r) return null;
  const how = r.mode === "batch" ? "scheduled" : "run by a person";
  return `Last reflection ${formatDate(r.session)} (${how}): ${r.note}.`;
}
