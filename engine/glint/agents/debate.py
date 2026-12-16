"""The debate (WT-33 step 2): who speaks, when the limit checker runs, and what reaches the fund.

Order of play, for one proposal:

1. **Analyst** proposes: what's new, thesis, variant view, valuation, the strongest case
   against; then action, size, cited claims, `p_thesis`, upside and downside, exit triggers, kill
   criteria, key unknowns, review horizon, conviction. Or it answers **no action**, with a reason.
   Code also turns a first proposal whose `p_thesis` is below `abstain.min_p_thesis`
   (config/agents.yaml), or missing, into no action, whatever the prose says (NEBULA.md N3).
   Either way the debate ends there, as "no action": no limit check, no further turn, no order.
2. **Limit check** (`proposal` stage) on the analyst's size. If it fails, the trade is cut to the
   largest size every limit passes; if no size passes, the debate is **blocked**.
3. **Risk** reads the checked proposal and gives the largest size it accepts.
4. **At most one analyst revision** (`max_revisions`), when risk accepts less than the checked
   size, then a **limit check** (`revision` stage) on the revised size. The threshold is not
   compared with a revision (WT-64's option 3, decided 2026-12-11): a risk manager who talks the
   size down shouldn't veto a trade it accepted, so a revision with a lower `p_thesis` goes on to
   the PM with its `p_thesis` shown. A revision may still be no action, the analyst's own answer
   or a revision with no `p_thesis` at all (code can't compare what isn't there), and that ends
   the debate the same way.
5. **PM**: approve, resize or reject, within the checked size (code cuts anything larger).
6. **Your decision** (human mode): approve at any size up to the checked size, or reject.
   Autonomous decisions exist in code (`decide_autonomously`) but can't be reached until WT-35's
   gate opens.
7. A **final limit check** (`decision` stage) on the fund as it stands then. It can cut the size
   again, or block the trade.
8. The **order** goes to the paper broker and fills at the next session's close.

**Sizes.** A size is a target weight. The *checked size* is the latest size the limit checker
let through: the proposed size if every limit passed, otherwise the checker's largest passing
size. Every later size (risk's, the PM's, yours) lies between the current weight and the checked
size: anyone after the checker may shrink the trade, never grow it (principle 11).

**Grounding.** Every turn goes through the gateway on the fund surface (verdicts allowed), with
the debate's own rules (`roles.turn_rules`). A turn is stored, and shown, only after it passes.
A turn that fails twice (or that can't reach a model at all) is stored as withheld, with no
output, and the debate stops (D21).

**Records.** Turns, checks and decisions are insert-only rows. The ledger gets a PROPOSAL event,
one LIMIT_CHECK event per check and a DECISION event that names every turn with its model,
prompt version, grounding and call, every check, and the debate's cost (principle 12). No write
transaction is held while a model is asked: the gateway writes its own `llm_calls` rows.

**No action** writes no `decisions` row: nobody decided on a trade. The turn that ended the
debate is stored as the model gave it (a forced no action keeps the whole proposal), with the
reason and who chose it beside its inputs, and a NO_ACTION ledger event is appended in the same
transaction, naming every turn and check as a DECISION event does. Every analyst turn stores
`abstain.min_p_thesis` beside its inputs: the value where the threshold applied to that answer,
null where it didn't (a revision; a review's hold, trim or sell). Rows stored before 2026-12-11
keep the value on a revision too: then it was compared.

**A holding review (WT-66)** is a debate on a name the fund already owns, opened by code when a
trigger fires (`triggers.py`), never by a request. It differs in four ways:

1. It opens at **hold**: the holding's weight, and no trade asked for. Its PROPOSAL event says
   it is a review and why it was due.
2. The analyst answers under its own prompt and format (`prompts/review.md`, `ReviewAnswer`):
   **hold**, or a trade (add, trim, sell). Either way a **REVIEW** event is appended with the
   turn: what it answered, what it was shown, and what code made of it.
3. **A hold ends the debate after that one turn**, as no action does: no limit check, no risk
   or PM turn, no order.
4. **No new evidence, no trade (NEBULA.md N4).** A trade that cites no evidence item and no
   claim from a filing newer than the last look becomes a hold with reason NO_NEW_EVIDENCE,
   whatever the prose says; the model's whole answer stays in the turn row. An exit trigger of
   the position that has fired is the one exception, and only for a trim or a sell. The
   probability threshold (`abstain.min_p_thesis`) applies to an add alone: in a review
   `p_thesis` is the probability that the thesis for owning the shares plays out, so a low one
   is the reason for a trim or a sell, not a reason to refuse it.

A trade that passes goes through every step above from the limit check on, unchanged: limit
check, risk, one revision, PM, your decision, the final check, the paper broker (so a sale after
a split meets the broker's own fraction rule, decisions/WT-26.md).
"""

import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field, replace
from typing import Any

from pydantic import BaseModel

from glint.agents import inputs as ins
from glint.agents import store
from glint.agents import triggers as tr
from glint.agents.roles import (
    HOLD_REASONS,
    NO_ACTION_REASONS,
    PURPOSES,
    REVIEW_ACTIONS,
    REVIEW_PURPOSE,
    SCHEMAS,
    SIZE_TOLERANCE,
    AnalystAnswer,
    NoActionAnswer,
    PmAnswer,
    ReviewAnswer,
    ReviewHold,
    ReviewTrade,
    RiskAnswer,
    TurnRules,
    is_no_action,
    load_review_prompt,
    load_role_prompt,
    stored_answer,
    turn_rules,
)
from glint.agents.store import (
    LIMIT_CHECKER,
    ROOM_ERROR,
    DebateRecord,
    DecisionTakenError,
    RoomError,
)
from glint.contracts.config import AgentsConfig, load_agents
from glint.contracts.enums import (
    AgentRole,
    DebateKind,
    DebateStatus,
    DecisionOutcome,
    Direction,
    FundMode,
    LedgerEventType,
    LimitStage,
    LlmSurface,
    ModelRole,
    NoActionReason,
    OrderSide,
    ProposalAction,
    TradeAction,
)
from glint.contracts.fund import OrderRequest
from glint.contracts.protocols import Clock
from glint.contracts.room import LimitCheck, ProposalRequest
from glint.core.log import get_logger, log_event
from glint.fund import ledger, limits
from glint.fund import mandate as mandates
from glint.fund import store as funds
from glint.fund.broker import PaperBroker
from glint.fund.ledger import WALL, Recorder
from glint.fund.prices import PriceBook
from glint.llm import format as fmt
from glint.llm.client import Completion, Gateway
from glint.llm.grounding import TickerResolver
from glint.llm.ladder import Work
from glint.memory import lessons as memory_lessons
from glint.memory import theses
from glint.research.digest import Digest
from glint.research.store import get_digest, get_report, latest_report
from glint.user.db import UserDatabase

log = get_logger("glint.agents")

EXIT_TRIGGER_KINDS = {
    "stop_loss": "return since the fill falls to the threshold",
    "take_profit": "return since the fill reaches the threshold",
    "lag_spy": "return since the fill minus SPY's return falls to the threshold",
}


class NoReportError(RoomError):
    """No research report on the current build for the name (the runner skips it)."""

    code = "NO_REPORT"


class DecisionError(RoomError):
    """A decision the debate can't take (wrong status, a size past the checked size)."""

    code = "INVALID_DECISION"


@dataclass
class Room:
    """What a debate needs: the user database, one build's prices, the gateway and a clock."""

    user_db: UserDatabase
    prices: PriceBook
    gateway: Gateway
    clock: Clock
    tickers: TickerResolver | None = None
    config: AgentsConfig = field(default_factory=load_agents)
    run_id: str | None = None  # groups calls under one per-run budget; default: per debate
    work: Work = Work.REQUESTED  # the spend ladder's kind (WT-68): the nightly run is SCHEDULED
    rec: Recorder = WALL
    on_event: Callable[[str], None] | None = None  # called with the debate id after each write
    on_completion: Callable[[Completion[Any]], None] | None = None  # each gateway answer
    evidence: ins.EvidenceSource | None = None  # what a holding review reads (WT-65's evidence)

    def connect(self) -> sqlite3.Connection:
        return self.user_db.connect()

    @property
    def owner_id(self) -> str:
        return self.user_db.ensure().id


# --- Sizes -------------------------------------------------------------------------------------


def checked_size(check: LimitCheck, size: float) -> float:
    """The size the checker lets through: the size itself if every limit passed, else the
    largest passing size."""
    return size if check.passed else check.max_size


def no_trade(check: LimitCheck, current: float) -> bool:
    return not check.passed and abs(check.max_size - current) <= SIZE_TOLERANCE


def within(size: float, current: float, bound: float) -> bool:
    lo, hi = sorted((current, bound))
    return lo - SIZE_TOLERANCE <= size <= hi + SIZE_TOLERANCE


def clamp(size: float, current: float, bound: float) -> float:
    lo, hi = sorted((current, bound))
    return min(max(size, lo), hi)


# --- Views of earlier turns ----------------------------------------------------------------------


CHOICES_NOTE = (
    "size, p_thesis, upside, downside, conviction and every threshold are the analyst's choices,"
    " not facts"
)


def kill_view(a: AnalystAnswer) -> list[dict[str, str]]:
    """The kill criteria as a model reads them: an exit trigger in words, or the condition."""
    triggers = {t.kind: t for t in a.exit_triggers}
    out: list[dict[str, str]] = []
    for k in a.kill_criteria or []:
        if k.exit_trigger is not None:
            words = ins.trigger_words(triggers[k.exit_trigger].grammar())
            # "code": the outcome reviews evaluate it if the decision keeps this trigger (the PM
            # may set its own). The CLI and the contract say so; a model reads the short form.
            out.append({"exit_trigger": words, "checked_by": "code"})
        elif k.filing_condition is not None:
            out.append({"filing_condition": k.filing_condition, "checked_by": "the next review"})
    return out


def analyst_view(a: AnalystAnswer) -> dict[str, Any]:
    """A proposal as the risk manager and the PM read it. Every number is formatted as the page
    shows it, so a later turn that quotes one writes what the inputs hold (grounding)."""
    view: dict[str, Any] = {
        "action": a.action.value,
        "size": fmt.format_frac(a.size),
        "whats_new": a.whats_new,
        "thesis": a.thesis,
        "variant_view": a.variant_view,
        "valuation": a.valuation,
        "case_against": a.case_against,
        "cited_claims": a.cited_claims,
        "p_thesis": None if a.p_thesis is None else fmt.format_frac(a.p_thesis),
        "upside": None if a.upside is None else fmt.format_frac(a.upside),
        "downside": None if a.downside is None else fmt.format_frac(a.downside),
        "exit_triggers": [ins.trigger_words(t.grammar()) for t in a.exit_triggers],
        "kill_criteria": kill_view(a),
        "key_unknowns": [
            {"question": u.question, "resolved_by": u.resolved_by} for u in a.key_unknowns or []
        ],
        "review_horizon_days": a.review_horizon_days,
        "conviction": fmt.format_score(a.conviction),
        "the_analysts_choices": CHOICES_NOTE,
    }
    if isinstance(a, ReviewTrade):  # a review's trade: what is new that it rests on
        view["cited_evidence"] = a.cited_evidence
        view["last_decisions_kill_criteria"] = [
            {"id": c.criterion, "status": c.status.replace("_", " ")} for c in a.criteria
        ]
    return {k: v for k, v in view.items() if v is not None}


# --- No action -----------------------------------------------------------------------------------


def min_p_thesis(config: AgentsConfig) -> float:
    """The abstention threshold (config/agents.yaml `abstain.min_p_thesis`, principle 8)."""
    floor = config.abstain.min_p_thesis
    if floor is None:
        raise RoomError("abstain.min_p_thesis isn't set in config/agents.yaml (principle 8)")
    return floor


def threshold_applies(*, revision: bool) -> bool:
    """Whether `abstain.min_p_thesis` is compared with an analyst answer in a proposal debate:
    with the first proposal only (WT-64's option 3, decided 2026-12-11), never a revision."""
    return not revision


def abstention(
    answer: AnalystAnswer | NoActionAnswer, config: AgentsConfig, *, revision: bool = False
) -> dict[str, Any] | None:
    """Why this analyst answer ends the debate with no action, or None when it is a proposal
    that goes on (to the limit checker; a revision, to its own check and then the PM).

    Two ways (NEBULA.md N3). The analyst answered no action itself: its reason and its words.
    Or code forces it: a first proposal whose `p_thesis` is below `abstain.min_p_thesis`
    (strictly), or missing, is no action, whatever its prose, size or conviction say. Limits are
    code (principle 11): nothing in the answer can argue past the threshold, and the model is
    never shown it. A revision (`revision=True`) is not compared with the threshold: a lower
    `p_thesis` after the risk manager's challenge goes on. A revision with no `p_thesis` is still
    no action, since code can't compare what isn't there. A review's add is compared as a first
    proposal is (`review_ruling`). The threshold is read from config only where it is compared."""
    if isinstance(answer, NoActionAnswer):
        return {
            "reason": answer.reason.value,
            "forced": False,
            "explanation": answer.explanation,
            "min_p_thesis": None,
        }
    if answer.p_thesis is None and revision:
        # As below, not reachable inside a debate today; the threshold doesn't apply, so none
        # is named.
        return {
            "reason": NoActionReason.LOW_PROBABILITY.value,
            "forced": True,
            "explanation": (
                "Code turned this revision into no action: it gives no p_thesis, and code"
                " can't compare what isn't there."
            ),
            "min_p_thesis": None,
        }
    if revision:
        return None
    floor = min_p_thesis(config)
    if answer.p_thesis is None:
        # Inside a debate the schema requires a probability, so this isn't reachable today. If a
        # proposal ever arrives without one, code can't compare it: it does not trade.
        return {
            "reason": NoActionReason.LOW_PROBABILITY.value,
            "forced": True,
            "explanation": (
                "Code turned this proposal into no action: it gives no p_thesis to compare with"
                f" the fund's threshold ({fmt.format_frac(floor)}, abstain.min_p_thesis)."
            ),
            "min_p_thesis": floor,
        }
    if answer.p_thesis < floor:
        return {
            "reason": NoActionReason.LOW_PROBABILITY.value,
            "forced": True,
            "explanation": (
                f"Code turned this proposal into no action: its p_thesis"
                f" ({fmt.format_frac(answer.p_thesis)}, the agent's estimate) is below the"
                f" fund's threshold ({fmt.format_frac(floor)}, abstain.min_p_thesis)."
            ),
            "min_p_thesis": floor,
        }
    return None


def risk_view(r: RiskAnswer) -> dict[str, Any]:
    return {
        "concerns": r.concerns,
        "largest_size_accepted": fmt.format_frac(r.max_size),
        "reasons": r.reasons,
    }


# --- A holding review's answer, as code reads it (WT-66) ------------------------------------------


@dataclass(frozen=True)
class ReviewRuling:
    """What code makes of a review's answer."""

    no_action: dict[str, Any] | None  # the hold's record; None: a trade that goes on
    basis: dict[str, list[str]]  # what is new that the answer rests on, by kind
    threshold_applied: bool  # the probability threshold was compared (an add)


def new_basis(answer: ReviewHold | ReviewTrade, ctx: ins.ReviewContext) -> dict[str, list[str]]:
    """What is new that an answer rests on: the evidence items it cites, the claims it cites
    that come from a filing no look has read, and, for a trim or a sell only, the position's
    exit triggers that a close has reached. Kinds with nothing are left out."""
    found = {
        "evidence": list(answer.cited_evidence),
        "claims": [k for k in answer.cited_claims if k in ctx.new_claims],
        "exit_triggers_fired": [],
    }
    if isinstance(answer, ReviewTrade) and answer.action in (TradeAction.TRIM, TradeAction.SELL):
        found["exit_triggers_fired"] = list(ctx.fired)
    return {kind: ids for kind, ids in found.items() if ids}


def review_ruling(
    answer: ReviewHold | ReviewTrade, config: AgentsConfig, ctx: ins.ReviewContext
) -> ReviewRuling:
    """Hold, or a trade that goes on to the limit checker. Pure.

    The analyst's hold stands as given. A trade must rest on something new (NEBULA.md N4):
    with nothing in `new_basis` it is a hold, reason NO_NEW_EVIDENCE, whatever its prose, size
    or conviction say. An add must also clear `abstain.min_p_thesis`, as any buy must; a trim
    or a sell is never refused for a low probability, which is its reason."""
    basis = new_basis(answer, ctx)
    if isinstance(answer, ReviewHold):
        hold = {
            "reason": answer.reason.value,
            "forced": False,
            "explanation": answer.explanation,
            "min_p_thesis": None,
        }
        return ReviewRuling(hold, basis, threshold_applied=False)
    if not basis:
        look = ctx.position.last_answered.session
        fired = (
            " An exit trigger that has fired supports a trim or a sell, never an add."
            if answer.action is TradeAction.ADD and ctx.fired
            else ""
        )
        hold = {
            "reason": NoActionReason.NO_NEW_EVIDENCE.value,
            "forced": True,
            "explanation": (
                f"Code turned this {answer.action.value} into a hold: it cites no evidence item"
                f" and no claim from a filing newer than the fund's last look ({look}), and no"
                f" exit trigger of the position has fired since then (NEBULA.md N4).{fired}"
            ),
            "min_p_thesis": None,
        }
        return ReviewRuling(hold, basis, threshold_applied=False)
    if answer.action is TradeAction.ADD:
        return ReviewRuling(abstention(answer, config), basis, threshold_applied=True)
    return ReviewRuling(None, basis, threshold_applied=False)


REVIEW_NOTE = (
    "This debate is a holding review: the fund already owns the company, hold was the default,"
    " and the analyst proposes a trade. Its size is the target weight after the trade. For a trim"
    " or a sell that is below the current weight: accept the proposed weight if you accept the"
    " trade, or a weight nearer the current one if you would sell less; the limit check then"
    " gives the smallest weight every limit allows, not the largest. The proposal's exit"
    " triggers are new ones, measured from this trade's own fill; the last decision's, under"
    " `review`, are measured from the fill that opened the position."
)


REVISION_NOTE = (
    "The risk manager has answered your first proposal, under `risk`, and accepts less of the"
    " trade than the limit check allowed. Give your one revised answer, whole: the kill criteria"
    " checked again, then either a smaller trade the same way (an add stays an add; a trim or a"
    " sell stays a reduction) or a hold. The rule on new evidence applies to it as to the first."
)


# --- Opening a debate ----------------------------------------------------------------------------


def current_report(
    con: sqlite3.Connection, owner_id: str, cik: str, build_id: str, report_id: str | None
) -> tuple[str, Digest]:
    """The report (id and digest) a debate reads: the given one, or the latest on the company.
    It must be on the current build: a report from another build is stale."""
    report = (
        get_report(con, owner_id, report_id) if report_id else latest_report(con, owner_id, cik)
    )
    if report is None or report.cik != cik:
        raise NoReportError("No research report on this company yet: run `glint research`")
    if report.build_id != build_id:
        raise NoReportError(
            f"The latest report is on build {report.build_id}, not the current {build_id}:"
            " run `glint research` again"
        )
    digest = get_digest(con, owner_id, report.id)
    assert digest is not None
    return report.id, digest


def open_debate(room: Room, request: ProposalRequest) -> DebateRecord:
    """Write the proposal (and its PROPOSAL event). The proposal opens at the name's current
    weight: no trade until the analyst proposes one."""
    ticker = request.ticker.strip().upper()
    ref = room.prices.company(ticker)
    if ref.cik is None:
        raise RoomError(f"No company with ticker {ticker!r} in build {room.prices.build_id}")
    min_p_thesis(room.config)  # refuse before anything is written if the threshold isn't set
    owner = room.owner_id
    with closing(room.connect()) as con:
        fund = funds.current(con, owner)
        if fund is None:
            raise RoomError("No fund yet: start one with `glint fund init`")
        report_id, digest = current_report(
            con, owner, ref.cik, room.prices.build_id, request.report_id
        )
        session = room.clock.session()
        state = ins.fund_state(con, owner, fund, room.prices, session=session, ticker=ticker)
        with ledger.transaction(con):
            pid = store.insert_proposal(
                con, owner, fund_id=fund.id, ticker=ticker, cik=ref.cik, action=request.action,
                direction=request.direction, size=state.weight(ticker), report_id=report_id,
                rec=room.rec,
            )  # fmt: skip
            ledger.append(
                con, owner, fund.id, LedgerEventType.PROPOSAL,
                {
                    "ticker": ticker, "cik": ref.cik, "action": request.action.value,
                    "direction": request.direction.value, "opening_size": state.weight(ticker),
                    "report_id": report_id, "build_id": room.prices.build_id,
                    "accessions": digest.accessions(),
                },
                session=session, ref_kind="proposal", ref_id=pid, rec=room.rec,
            )  # fmt: skip
        rec = store.read(con, owner, pid)
    _notify(room, pid)
    return rec


def open_review(room: Room, ctx: ins.ReviewContext) -> DebateRecord:
    """Write a holding review's proposal row and its PROPOSAL event. It opens at hold: the
    holding's weight, no trade asked for. The event says it is a review and why it was due, so
    neither can be rewritten later (principle 12)."""
    pos = ctx.position
    ref = room.prices.company(pos.ticker)
    if ref.cik is None:
        raise RoomError(f"No company with ticker {pos.ticker!r} in build {room.prices.build_id}")
    min_p_thesis(room.config)  # refuse before anything is written if a threshold isn't set
    review_thresholds(room.config)
    if not ctx.triggers:
        raise RoomError(f"{pos.ticker} isn't due for review: no trigger fired")
    owner = room.owner_id
    with closing(room.connect()) as con:
        fund = funds.current(con, owner)
        if fund is None:
            raise RoomError("No fund yet: start one with `glint fund init`")
        report_id, digest = current_report(con, owner, ref.cik, room.prices.build_id, None)
        session = room.clock.session()
        if session != ctx.session:
            raise RoomError(f"The review was prepared for {ctx.session}, not session {session}")
        state = ins.fund_state(con, owner, fund, room.prices, session=session, ticker=pos.ticker)
        weight = state.weight(pos.ticker)
        if weight <= SIZE_TOLERANCE:
            raise RoomError(f"The fund doesn't hold {pos.ticker}: there is nothing to review")
        with ledger.transaction(con):
            pid = store.insert_proposal(
                con, owner, fund_id=fund.id, ticker=pos.ticker, cik=ref.cik,
                action=ProposalAction.HOLD, direction=Direction.LONG, size=weight,
                report_id=report_id, rec=room.rec,
            )  # fmt: skip
            ledger.append(
                con, owner, fund.id, LedgerEventType.PROPOSAL,
                {
                    "ticker": pos.ticker, "cik": ref.cik, "action": ProposalAction.HOLD.value,
                    "direction": Direction.LONG.value, "opening_size": weight,
                    "report_id": report_id, "build_id": room.prices.build_id,
                    "accessions": digest.accessions(),
                    "kind": DebateKind.REVIEW.value,
                    "triggers": [t.model_dump(mode="json") for t in ctx.triggers],
                    "last_look": pos.last_answered.session.isoformat(),
                    "basis_decision_id": pos.basis.decision_id,
                    # What it lists, known before any answer: if the review is withheld, these
                    # filings don't make the holding due again every session, and stay unread.
                    "evidence_listed": ctx.filings_shown,
                },
                session=session, ref_kind="proposal", ref_id=pid, rec=room.rec,
            )  # fmt: skip
        rec = store.read(con, owner, pid)
    _notify(room, pid)
    return rec


def review_thresholds(config: AgentsConfig) -> tr.Thresholds:
    """The review thresholds (config/agents.yaml `reviews`), every one set (principle 8)."""
    try:
        return tr.thresholds(config.reviews)
    except ValueError as exc:
        raise RoomError(str(exc)) from exc


# --- Running it -----------------------------------------------------------------------------------


@dataclass
class _Debate:
    """One debate's working state while it runs."""

    room: Room
    record: DebateRecord
    digest: Digest
    context: dict[str, Any]
    state: ins.FundState
    sector: Any
    rules: TurnRules
    run_id: str
    turns: int = 0
    no_action: dict[str, Any] | None = None  # set by the analyst turn that ended the debate
    review: ins.ReviewContext | None = None  # a holding review: what it read and is held to
    analyst_turns: int = 0  # analyst turns taken so far: the second one is a revision

    @property
    def pid(self) -> str:
        return self.record.proposal.id

    @property
    def current(self) -> float:
        return self.record.proposal.size

    def base_inputs(self) -> dict[str, Any]:
        r, p = self.room, self.record.proposal
        holdings = [h.ticker for h in self.state.book.holdings]
        cfg = r.config.debate
        with closing(r.connect()) as con:
            hist = ins.history(con, r.owner_id, p.fund_id, p.cik)
            thesis = theses.latest(con, r.owner_id, p.fund_id, p.cik)
            did = None if thesis is None else theses.fund_did(con, r.owner_id, thesis)
        extra: dict[str, Any] = {}
        if thesis is not None and did is not None:  # WT-67 (N5): the latest version only
            extra[theses.PROMPT_KEY] = theses.prompt_view(thesis, did)
        return {
            "ticker": p.ticker,
            "company": self.digest.company.display_name or self.digest.company.name,
            "current_weight": fmt.format_frac(self.current),
            "book": ins.book_view(self.state, r.prices),
            "mandate": ins.mandate_view(self.state.mandate),
            "correlations": ins.correlation_view(
                ins.correlations(
                    r.prices, p.ticker, holdings, self.state.session, cfg.correlation_sessions
                ),
                cfg.correlation_sessions,
            ),
            "earlier_decisions_on_this_company": hist,
            **extra,
        }

    def lessons(self) -> dict[str, Any]:
        """The approved, unexpired lessons under their one heading (WT-67, N6), for the analyst
        and the PM; empty when none is active, so the inputs are what they were before."""
        r = self.room
        with closing(r.connect()) as con:
            block = memory_lessons.for_prompt(
                con, r.owner_id, self.record.proposal.fund_id, self.state.session,
                r.config.lessons,
            )  # fmt: skip
        return {} if block is None else {memory_lessons.PROMPT_KEY: block}

    def turn(
        self, role: AgentRole, inputs: dict[str, Any]
    ) -> tuple[BaseModel | None, Completion[Any]]:
        r = self.room
        limit = r.config.debate.max_turns
        if limit is None or self.turns >= limit:
            raise RoomError(f"the debate reached max_turns ({limit}) in config/agents.yaml")
        inputs = {"role": role.value, **inputs}  # one prompt for all roles: this picks the brief
        # A review's analyst answers under the review prompt and format; its risk manager and
        # PM, if a trade gets that far, are the room's.
        reviewing = self.review is not None and role is AgentRole.ANALYST
        revision = role is AgentRole.ANALYST and self.analyst_turns > 0
        with turn_rules(self.rules):
            c = r.gateway.complete(
                purpose=REVIEW_PURPOSE if reviewing else PURPOSES[role],
                prompt=load_review_prompt() if reviewing else load_role_prompt(role),
                inputs=inputs,
                context=self.context,
                schema=ReviewAnswer if reviewing else SCHEMAS[role],
                model_role=ModelRole.REASONING,
                surface=LlmSurface.FUND,
                tickers=r.tickers,
                run_id=self.run_id,
                ref_kind="proposal",
                ref_id=self.pid,
                work=r.work,
            )
        self.turns += 1
        if role is AgentRole.ANALYST:
            self.analyst_turns += 1
        if r.on_completion is not None:
            r.on_completion(c)
        record_inputs = {
            "build_id": r.prices.build_id,
            "report_id": self.record.proposal.report_id,
            "digest_version": self.digest.version,
            "accessions": self.digest.accessions(),
            "session": self.state.session.isoformat(),
            "mandate_version": self.state.mandate.version,
            "inputs": inputs,
        }
        answer = None if c.answer is None else c.answer.own()
        if answer is None:
            record_inputs["withheld_because"] = c.plain_reason.value if c.plain_reason else None
            record_inputs["grounding_reasons"] = c.grounding.reasons if c.grounding else []
        ruling: ReviewRuling | None = None
        threshold: float | None = None  # abstain.min_p_thesis, where it is compared
        if self.review is not None and isinstance(answer, ReviewHold | ReviewTrade):
            # What code made of the answer goes beside the inputs: what was new that it rested
            # on, and the threshold where one was compared (an add), null where none was.
            ruling = review_ruling(answer, r.config, self.review)
            record_inputs["review"] = {
                "last_look": self.review.position.last_answered.session.isoformat(),
                "new_basis": ruling.basis,
                "evidence_shown": self.review.filings_shown,
            }
            threshold = min_p_thesis(r.config) if ruling.threshold_applied else None
            record_inputs["abstain"] = {"min_p_thesis": threshold}
            self.no_action = ruling.no_action
            if self.no_action is not None:
                record_inputs["no_action"] = self.no_action
        elif isinstance(answer, AnalystAnswer | NoActionAnswer):
            # The threshold goes beside the inputs where it applies (the first proposal), so the
            # row says what code compared the answer with; null on a revision, which isn't
            # compared. It is never in `inputs`: the model isn't shown it.
            if threshold_applies(revision=revision):
                threshold = min_p_thesis(r.config)
            record_inputs["abstain"] = {"min_p_thesis": threshold}
            self.no_action = abstention(answer, r.config, revision=revision)
            if self.no_action is not None:
                record_inputs["no_action"] = self.no_action
        with closing(r.connect()) as con, ledger.transaction(con):
            tid = store.insert_turn(
                con, r.owner_id, proposal_id=self.pid, order=self.turns, agent=role,
                model=c.model, prompt_version=c.prompt_version, inputs=record_inputs,
                # A forced no action keeps the model's whole proposal (N3).
                output=None if answer is None else answer.model_dump(mode="json"),
                llm_call_id=c.call_id, rec=r.rec,
            )  # fmt: skip
            if role is AgentRole.ANALYST and answer is not None:
                p = self.record.proposal
                theses.write(
                    con, r.owner_id, fund_id=p.fund_id, cik=p.cik, ticker=p.ticker,
                    direction=p.direction, proposal_id=self.pid, turn_id=tid, answer=answer,
                    revision=revision, model=c.model, prompt_version=c.prompt_version,
                    build_id=r.prices.build_id, session=self.state.session,
                )  # fmt: skip
            if ruling is not None and self.review is not None and self.turns == 1:
                # The review's answer, a hold or a trade: one REVIEW event, with the turn.
                assert isinstance(answer, ReviewHold | ReviewTrade)
                _append_review(
                    con, r, self.state, self.review, pid=self.pid, turn_id=tid, answer=answer,
                    ruling=ruling, accessions=self.digest.accessions(),
                )  # fmt: skip
            elif self.no_action is not None and answer is not None:
                _append_no_action(
                    con, r, self.state, pid=self.pid, turn_id=tid, no_action=self.no_action,
                    answer=answer, threshold=threshold,
                )  # fmt: skip
        _notify(r, self.pid)
        return answer, c

    def check(self, size: float, stage: LimitStage) -> LimitCheck:
        p = self.record.proposal
        c, read = ins.run_check(
            self.state, p.ticker, self.sector, size=size, direction=p.direction, stage=stage
        )
        _record_check(self.room, self.state, self.pid, c, read)
        return c


def _record_check(
    room: Room, state: ins.FundState, pid: str, c: LimitCheck, read: dict[str, object]
) -> None:
    owner = room.owner_id
    with closing(room.connect()) as con, ledger.transaction(con):
        cid = mandates.record_check(con, owner, pid, c, read)
        ledger.append(
            con, owner, state.fund.id, LedgerEventType.LIMIT_CHECK,
            {
                "proposal_id": pid, "stage": c.stage.value, "passed": c.passed,
                "max_size": c.max_size, "mandate_version": c.mandate_version,
                "failed": [r.sentence for r in c.results if not r.passed],
            },
            session=state.session, ref_kind="limit_check", ref_id=cid, rec=room.rec,
        )  # fmt: skip
    _notify(room, pid)


def _append_no_action(
    con: sqlite3.Connection,
    room: Room,
    state: ins.FundState,
    *,
    pid: str,
    turn_id: str,
    no_action: dict[str, Any],
    answer: BaseModel,
    threshold: float | None,
) -> None:
    """The NO_ACTION ledger event, in the transaction that stores the turn it points at.
    `threshold`: `abstain.min_p_thesis` where it applied to the turn, else None (a revision)."""
    owner = room.owner_id
    record = store.read(con, owner, pid)
    ledger.append(
        con, owner, state.fund.id, LedgerEventType.NO_ACTION,
        {
            "proposal_id": pid, "ticker": record.proposal.ticker, "cik": record.proposal.cik,
            "action": record.proposal.action.value, "reason": no_action["reason"],
            "forced": no_action["forced"], "p_thesis": getattr(answer, "p_thesis", None),
            "min_p_thesis": threshold, "build_id": room.prices.build_id,
            "turns": _turns_payload(record), "checks": _checks_payload(record),
            "cost_usd": store.debate_cost(con, owner, pid),
        },
        session=state.session, ref_kind="agent_turn", ref_id=turn_id, rec=room.rec,
    )  # fmt: skip


def _append_review(
    con: sqlite3.Connection,
    room: Room,
    state: ins.FundState,
    ctx: ins.ReviewContext,
    *,
    pid: str,
    turn_id: str,
    answer: ReviewHold | ReviewTrade,
    ruling: ReviewRuling,
    accessions: list[str],
) -> None:
    """The REVIEW ledger event, in the transaction that stores the turn it points at: what the
    analyst answered, what code made of it, and what the review was shown. Later reviews read
    `evidence_shown` and `accessions` to tell what is new to them."""
    owner = room.owner_id
    record = store.read(con, owner, pid)
    hold = ruling.no_action
    low_p = hold is not None and hold["reason"] == NoActionReason.LOW_PROBABILITY.value
    ledger.append(
        con, owner, state.fund.id, LedgerEventType.REVIEW,
        {
            "proposal_id": pid, "ticker": record.proposal.ticker, "cik": record.proposal.cik,
            "answer": "hold" if isinstance(answer, ReviewHold) else answer.action.value,
            "hold": hold is not None,
            "reason": None if hold is None else hold["reason"],
            "forced": hold is not None and hold["forced"],
            "p_thesis": answer.p_thesis,
            "min_p_thesis": min_p_thesis(room.config) if low_p else None,
            "last_look": ctx.position.last_answered.session.isoformat(),
            "triggers": [t.kind.value for t in ctx.triggers],
            "new_basis": ruling.basis,
            "evidence_shown": ctx.filings_shown,
            "evidence_items": sorted(ctx.evidence_ids),
            "evidence_incomplete": sorted(ctx.incomplete),
            "evidence_cited": list(answer.cited_evidence),
            "criteria": [{"id": c.criterion, "status": c.status} for c in answer.criteria],
            "accessions": accessions, "build_id": room.prices.build_id,
            "turns": _turns_payload(record), "checks": _checks_payload(record),
            "cost_usd": store.debate_cost(con, owner, pid),
        },
        session=state.session, ref_kind="agent_turn", ref_id=turn_id, rec=room.rec,
    )  # fmt: skip


def _block(room: Room, state: ins.FundState, pid: str, c: LimitCheck) -> None:
    """The limit checker allowed no trade: a decision by the checker, and the debate ends."""
    failed = [r.sentence for r in c.results if not r.passed]
    if not failed:  # a short in fund v1, refused before the checker could say more (D5)
        failed = ["Fund v1 holds longs and cash only (PLAN.md D5)."]
    reason = "The limit checker allows no trade: " + " ".join(failed)
    _write_decision(
        room, state, pid, mode=_mode(room, state), actor=LIMIT_CHECKER,
        outcome=DecisionOutcome.REJECT, size=None, reason=reason, exit_triggers=[],
    )  # fmt: skip


def _mode(room: Room, state: ins.FundState) -> FundMode:
    with closing(room.connect()) as con:
        return funds.mode(con, room.owner_id, state.fund.id)


def run_debate(
    room: Room, proposal_id: str, review: ins.ReviewContext | None = None
) -> DebateRecord:
    """Run every turn of an opened debate until it awaits a decision, or stops. `review`: what
    a holding review read (`start_review` passes it; a proposal has none)."""
    owner = room.owner_id
    with closing(room.connect()) as con:
        record = store.read(con, owner, proposal_id)
        if record.status is not DebateStatus.RUNNING or record.turns or record.checks:
            raise RoomError(f"Debate {proposal_id} has already run ({record.status.value})")
        if (record.kind is DebateKind.REVIEW) != (review is not None):
            raise RoomError(
                f"Debate {proposal_id} is a {record.kind.value}: a holding review runs from"
                " `glint fund review`, with what it read; a proposal has no review to read"
            )
        fund = funds.get(con, owner, record.proposal.fund_id)
        assert record.proposal.report_id is not None
        digest = get_digest(con, owner, record.proposal.report_id)
        assert digest is not None
        session = room.clock.session()
        state = ins.fund_state(
            con, owner, fund, room.prices, session=session, ticker=record.proposal.ticker
        )
    d = _Debate(
        room=room,
        record=record,
        digest=digest,
        context=ins.digest_context(digest),
        state=state,
        sector=room.prices.company(record.proposal.ticker).sector,
        rules=TurnRules(
            ticker=record.proposal.ticker,
            claim_keys=frozenset(ins.claims_view(digest)),
            review_horizons=tuple(room.config.review_horizons_days),
            current_weight=record.proposal.size,
            review=review is not None,
            evidence_ids=frozenset() if review is None else review.evidence_ids,
            criteria=() if review is None else review.to_check,
        ),
        run_id=room.run_id or proposal_id,
        review=review,
    )
    try:
        _play(d)
    except Exception as exc:  # end the debate with a row, so it never stays "running"
        _write_decision(
            room, state, proposal_id, mode=_mode(room, state), actor=ROOM_ERROR,
            outcome=DecisionOutcome.REJECT, size=None,
            reason=f"The debate stopped on an error: {type(exc).__name__}: {exc}",
            exit_triggers=[],
        )  # fmt: skip
        raise
    with closing(room.connect()) as con:
        final = store.read(con, owner, proposal_id)
        cost = store.debate_cost(con, owner, proposal_id)
    log_event(
        log, "debate_cost", debate=proposal_id, ticker=final.proposal.ticker,
        status=final.status.value, turns=len(final.turns), cost_usd=round(cost, 6),
    )  # fmt: skip
    awaiting = final.status is DebateStatus.AWAITING_DECISION
    if awaiting and _mode(room, state) is FundMode.AUTONOMOUS and autonomous_gate_open(room):
        return decide_autonomously(room, proposal_id)  # unreachable until WT-35's gate
    return final


def _play(d: _Debate) -> None:
    room, current = d.room, d.current
    p = d.record.proposal

    if p.direction is Direction.SHORT:  # fund v1 holds longs only (D5): the checker says so
        c = d.check(current, LimitStage.PROPOSAL)
        _block(room, d.state, d.pid, c)
        return

    base = d.base_inputs()
    lessons = d.lessons()  # the analyst's and the PM's only (WT-67)
    now = ins.headroom(d.state, p.ticker, d.sector)
    limits_now = {"largest_size_every_limit_allows": fmt.format_frac(now.max_size)}
    shared: dict[str, Any] = {}  # what a review's risk manager and PM read besides the debate
    if d.review is None:
        allowed = {
            "review_horizons_days": list(room.config.review_horizons_days),
            "exit_trigger_kinds": EXIT_TRIGGER_KINDS,
            "no_action_reasons": {code.value: why for code, why in NO_ACTION_REASONS.items()},
        }
        analyst_inputs = {
            **base,
            "requested_action": p.action.value,
            "limits_now": limits_now,
            "allowed": allowed,
            **lessons,
        }
    else:
        view = ins.review_view(d.review, current, room.prices)
        analyst_inputs = {
            **base,
            "review": view,
            "limits_now": limits_now,
            "allowed": {
                "trades": REVIEW_ACTIONS,
                "review_horizons_days": list(room.config.review_horizons_days),
                "exit_trigger_kinds": EXIT_TRIGGER_KINDS,
                "hold_reasons": {code.value: why for code, why in HOLD_REASONS.items()},
            },
            **lessons,
        }
        shared = {"review": {"what_this_is": REVIEW_NOTE, **view}}
    answer, _ = d.turn(AgentRole.ANALYST, analyst_inputs)
    if not isinstance(answer, AnalystAnswer) or d.no_action is not None:
        return  # withheld, or no action (the analyst's own, or forced by code)
    first = answer
    check = d.check(first.size, LimitStage.PROPOSAL)
    if no_trade(check, current):
        _block(room, d.state, d.pid, check)
        return
    size = checked_size(check, first.size)

    risk_inputs = {
        **base,
        **shared,
        "proposal": analyst_view(first),
        "limit_check": ins.check_view(check, current, first.size),
        "checked_size": fmt.format_frac(size),
    }
    risk, _ = d.turn(AgentRole.RISK, risk_inputs)
    if not isinstance(risk, RiskAnswer):
        return

    latest = first
    revisions = room.config.debate.max_revisions
    risk_size = clamp(risk.max_size, current, size)
    if revisions > 0 and abs(risk_size - size) > SIZE_TOLERANCE:
        revision: dict[str, Any] = {
            "your_first_proposal": analyst_view(first),
            "limit_check": ins.check_view(check, current, first.size),
            "checked_size": fmt.format_frac(size),
            "risk": risk_view(risk),
        }
        if d.review is not None:
            # The review prompt has no revision section (adding one would change every review
            # request), so the block says what it is. The revision stays on the first trade's
            # side: the risk manager assessed that trade, not its opposite.
            revision = {"what_to_do": REVISION_NOTE, **revision}
            d.rules = replace(d.rules, side=1 if first.size > current else -1)
        revised, _ = d.turn(AgentRole.ANALYST, {**analyst_inputs, "revision": revision})
        if not isinstance(revised, AnalystAnswer) or d.no_action is not None:
            return  # withheld, or the revision is no action
        latest = revised
        check = d.check(revised.size, LimitStage.REVISION)
        if no_trade(check, current):
            _block(room, d.state, d.pid, check)
            return
        size = checked_size(check, revised.size)

    debate: dict[str, Any] = {"analyst": analyst_view(first), "risk": risk_view(risk)}
    if latest is not first:
        debate["analyst_revision"] = analyst_view(latest)
    d.turn(
        AgentRole.PM,
        {
            **base,
            **shared,
            "debate": debate,
            "limit_check": ins.check_view(check, current, latest.size),
            "checked_size": fmt.format_frac(size),
            **lessons,
        },
    )


# --- Deciding ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Terms:
    """What a debate puts to the decision: the checked size and the PM's call within it."""

    current: float
    checked: float
    pm_outcome: DecisionOutcome | None
    pm_size: float | None  # cut to the checked size; None when the PM rejected
    exit_triggers: list[str]


def terms(record: DebateRecord) -> Terms:
    current = record.proposal.size
    analyst = record.latest(AgentRole.ANALYST)
    pm = record.latest(AgentRole.PM)
    if analyst is None or analyst.output is None or not record.checks:
        raise DecisionError("The debate has no checked proposal")
    if is_no_action(analyst.output) or record.status is DebateStatus.NO_ACTION:
        raise DecisionError("The debate ended with no action: there is no trade to decide")
    a = stored_answer(AgentRole.ANALYST, analyst.output)  # a proposal, or a review's trade
    if not isinstance(a, AnalystAnswer):
        raise DecisionError("The debate has no proposal to decide on")
    stages = (LimitStage.PROPOSAL, LimitStage.REVISION)
    last = [c.check for c in record.checks if c.check.stage in stages][-1]
    checked = checked_size(last, a.size)
    triggers = [t.grammar() for t in a.exit_triggers]
    if pm is None or pm.output is None:
        return Terms(current, checked, None, None, triggers)
    call = PmAnswer.model_validate(pm.output)
    if call.exit_triggers:
        triggers = [t.grammar() for t in call.exit_triggers]
    if call.outcome is DecisionOutcome.REJECT:
        return Terms(current, checked, call.outcome, None, triggers)
    return Terms(current, checked, call.outcome, clamp(call.size, current, checked), triggers)


def decide(
    room: Room,
    proposal_id: str,
    outcome: DecisionOutcome,
    *,
    size: float | None = None,
    reason: str | None = None,
    actor: str | None = None,
    mode: FundMode = FundMode.HUMAN,
) -> DebateRecord:
    """Your decision. Approve at any size between the current weight and the checked size (the
    PM's size if you give none), or reject. The limit checker runs once more on the fund as it
    stands now; an approved trade then goes to the paper broker."""
    owner = room.owner_id
    with closing(room.connect()) as con:
        record = store.read(con, owner, proposal_id)
        fund = funds.get(con, owner, record.proposal.fund_id)
        session = room.clock.session()
        state = ins.fund_state(
            con, owner, fund, room.prices, session=session, ticker=record.proposal.ticker
        )
    if record.status is not DebateStatus.AWAITING_DECISION:
        raise DecisionError(f"Debate {proposal_id} is {record.status.value}, not awaiting one")
    t = terms(record)
    who = actor or owner
    if outcome is DecisionOutcome.REJECT:
        try:
            _write_decision(
                room, state, proposal_id, mode=mode, actor=who, outcome=outcome, size=None,
                reason=reason, exit_triggers=t.exit_triggers,
            )  # fmt: skip
        except DecisionTakenError as exc:
            raise DecisionError(exc.message) from exc
        return _reread(room, proposal_id)
    if outcome is not DecisionOutcome.APPROVE:
        raise DecisionError("A decision approves or rejects; the size says how much")
    chosen = size if size is not None else t.pm_size
    if chosen is None:
        raise DecisionError("The PM rejected the trade: give a size to approve it anyway")
    if not within(chosen, t.current, t.checked) or abs(chosen - t.current) <= SIZE_TOLERANCE:
        raise DecisionError(
            f"The size must be between the current weight ({fmt.format_frac(t.current)}) and the"
            f" checked size ({fmt.format_frac(t.checked)}), and not equal to the current weight"
        )
    p = record.proposal
    now = state.weight(p.ticker)
    up = t.checked > t.current
    if (chosen - now if up else now - chosen) <= SIZE_TOLERANCE:
        raise DecisionError(
            f"The fund now holds {fmt.format_frac(now)} of {p.ticker} (with orders waiting to"
            f" fill): {fmt.format_frac(chosen)} would {'not add to' if up else 'not trim'} it."
            " Start a new debate."
        )
    sector = room.prices.company(p.ticker).sector
    final, read = ins.run_check(
        state, p.ticker, sector, size=chosen, direction=p.direction, stage=LimitStage.DECISION
    )
    _record_check(room, state, proposal_id, final, read)
    if no_trade(final, now):
        _block(room, state, proposal_id, final)
        return _reread(room, proposal_id)
    traded = checked_size(final, chosen)
    why = reason
    result = DecisionOutcome.APPROVE
    if abs(traded - chosen) > SIZE_TOLERANCE:
        result = DecisionOutcome.RESIZE
        cut = (
            f"The limit checker cut the size from {fmt.format_frac(chosen)} to"
            f" {fmt.format_frac(traded)} at decision time."
        )
        why = f"{reason} {cut}" if reason else cut
    try:
        did = _write_decision(
            room, state, proposal_id, mode=mode, actor=who, outcome=result, size=traded,
            reason=why, exit_triggers=t.exit_triggers,
        )  # fmt: skip
    except DecisionTakenError as exc:  # a concurrent decision got there first: no second order
        raise DecisionError(exc.message) from exc
    _place_order(room, state, pid=proposal_id, ticker=p.ticker, size=traded, did=did)
    return _reread(room, proposal_id)


def autonomous_gate_open(room: Room) -> bool:
    """WT-35's gate (D8). Closed until WT-35 builds `glint.agents.autonomy`: no setting opens it."""
    return False


def decide_autonomously(room: Room, proposal_id: str) -> DebateRecord:
    """The PM's call as the decision, with the same final limit check. Unreachable until WT-35."""
    if not autonomous_gate_open(room):
        raise DecisionError("Autonomous decisions need WT-35's gate (PLAN.md D8)")
    with closing(room.connect()) as con:
        t = terms(store.read(con, room.owner_id, proposal_id))
    if t.pm_outcome is DecisionOutcome.REJECT or t.pm_size is None:
        return decide(room, proposal_id, DecisionOutcome.REJECT, reason="The PM rejected it",
                      actor="agent:pm", mode=FundMode.AUTONOMOUS)  # fmt: skip
    return decide(room, proposal_id, DecisionOutcome.APPROVE, size=t.pm_size, actor="agent:pm",
                  mode=FundMode.AUTONOMOUS)  # fmt: skip


def _write_decision(
    room: Room,
    state: ins.FundState,
    pid: str,
    *,
    mode: FundMode,
    actor: str,
    outcome: DecisionOutcome,
    size: float | None,
    reason: str | None,
    exit_triggers: list[str],
) -> str:
    owner = room.owner_id
    with closing(room.connect()) as con:
        record = store.read(con, owner, pid)
        cost = store.debate_cost(con, owner, pid)
        with ledger.transaction(con):
            did = store.insert_decision(
                con, owner, proposal_id=pid, mode=mode, actor=actor, outcome=outcome, size=size,
                reason=reason, exit_triggers=exit_triggers, rec=room.rec,
            )  # fmt: skip
            ledger.append(
                con, owner, state.fund.id, LedgerEventType.DECISION,
                {
                    "proposal_id": pid, "ticker": record.proposal.ticker, "mode": mode.value,
                    "actor": actor, "outcome": outcome.value, "size": size, "reason": reason,
                    "exit_triggers": exit_triggers, "build_id": room.prices.build_id,
                    "turns": _turns_payload(record), "checks": _checks_payload(record),
                    "cost_usd": cost,
                },
                session=state.session, ref_kind="decision", ref_id=did, rec=room.rec,
            )  # fmt: skip
    _notify(room, pid)
    return did


def _turns_payload(record: DebateRecord) -> list[dict[str, Any]]:
    """Every turn as a ledger event names it: agent, model, prompt version, grounding, call and
    inputs (principle 12)."""
    return [
        {
            "order": t.turn.order, "agent": t.turn.agent.value,
            "model": t.turn.model, "prompt_version": t.turn.prompt_version,
            "grounded": t.turn.grounded, "withheld": t.turn.withheld,
            "llm_call_id": t.llm_call_id, "turn_id": t.id,
            "build_id": t.inputs.get("build_id"),
            "accessions": t.inputs.get("accessions", []),
        }
        for t in record.turns
    ]  # fmt: skip


def _checks_payload(record: DebateRecord) -> list[dict[str, Any]]:
    return [
        {"check_id": c.id, "stage": c.check.stage.value, "passed": c.check.passed,
         "max_size": c.check.max_size, "mandate_version": c.check.mandate_version}
        for c in record.checks
    ]  # fmt: skip


def _place_order(
    room: Room, state: ins.FundState, *, pid: str, ticker: str, size: float, did: str
) -> None:
    quote = state.prices.quotes[ticker]
    assert quote.close is not None  # the final check passed, so the name has a close
    q = limits.order_quantity(state.book, ticker, quote.close, size)
    if abs(q) <= 0:
        return
    side = OrderSide.BUY if q > 0 else OrderSide.SELL
    with closing(room.connect()) as con:
        broker = PaperBroker(con, room.owner_id, room.prices, room.clock, room.rec)
        broker.submit(
            OrderRequest(
                fund_id=state.fund.id, ticker=ticker, side=side, quantity=abs(q), decision_id=did
            )
        )
    _notify(room, pid)


def _reread(room: Room, pid: str) -> DebateRecord:
    with closing(room.connect()) as con:
        return store.read(con, room.owner_id, pid)


def _notify(room: Room, debate_id: str) -> None:
    if room.on_event is not None:
        room.on_event(debate_id)


def start_and_run(room: Room, request: ProposalRequest) -> DebateRecord:
    """Open a debate and run it (the CLI's and the runner's path)."""
    record = open_debate(room, request)
    return run_debate(room, record.proposal.id)


def start_review(room: Room, ctx: ins.ReviewContext) -> DebateRecord:
    """Open a holding review and run it (`glint fund review`'s path)."""
    record = open_review(room, ctx)
    return run_debate(room, record.proposal.id, review=ctx)
