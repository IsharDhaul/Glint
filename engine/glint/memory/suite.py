"""The reflection's recording suite (WT-67): `glint llm record glint.memory.suite:run` (one call
on Opus 5.5, about $0.06).

A throwaway fund on the first live debate's frozen world (`glint.agents.live`: Adobe's real
filings and prices, 2026-06-01 to 2026-12-03) makes five planted decisions on ADBE, a month
apart, each a whole debate played by a local transport at no cost and approved by a planted
person: a buy, an add, a trim, an add, a sale. The fund's own session loop fills each at the next
close and writes its outcome reviews at 30 and 90 days from the real closes. At the world's last
session five decisions have a 30-day review, three a 90-day one. Then the reflection reads them
and is asked once, live, as a person's run.

**What is planted, and what is real.** The decisions are planted: their answers are written below,
labelled in their own prose ("Planted by the reflection suite"), and their probabilities and
ranges are stand-ins chosen here, not a model's. Their outcomes are real: every return is the fund
code's, from Adobe's and SPY's real closes. So the lessons recorded here are a model's reading of
planted choices against real prices: a test fixture, never the fund's record. Nothing fictional is
attached to the company (principle 13): the planted prose names no figure.

**Where rows go.** A throwaway database, never `data/user.sqlite` (principle 9). The reflection's
call row is copied back so the month's spend counts; the planted decisions' rows are not (no model
was asked).
"""

import json
import tempfile
from collections.abc import Generator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from glint.agents import inputs as ins
from glint.agents import suite as agents_suite
from glint.agents.debate import Room, decide, open_debate, run_debate
from glint.agents.live import LiveWorld, load_world
from glint.agents.review_suite import copy_run_calls
from glint.agents.roles import room_answer
from glint.contracts.config import AgentsConfig, load_agents
from glint.contracts.enums import (
    AgentRole,
    DebateStatus,
    DecisionOutcome,
    ReflectionMode,
    TradeAction,
)
from glint.contracts.room import ProposalRequest
from glint.fund import engine
from glint.fund import store as funds
from glint.fund.clock import ReplayClock
from glint.fund.ledger import WALL, Recorder, deterministic_recorder
from glint.llm.client import Completion, Gateway
from glint.llm.transport import RawResponse, Request, Usage
from glint.memory import reflection
from glint.research.store import save_report
from glint.user.db import UserDatabase

STAMP = datetime(2026, 12, 3, 21, 0, tzinfo=UTC)  # the world's last session, after the close
SUITE = "memory_suite_run"  # the recordings folder `resolve_suite` names for this module
NOTE = "Planted by the reflection suite, not a model's answer."
PLANTED_BY = "a person (planted by the reflection suite)"
STOP_LOSS = -0.15


@dataclass(frozen=True)
class Planted:
    """One planted decision: the session it is made at, the trade and the stand-in choices."""

    decided: date
    action: TradeAction
    size: float
    p_thesis: float
    upside: float
    downside: float
    thesis: str


DECISIONS = (
    Planted(date(2026, 9, 1), TradeAction.BUY, 0.05, 0.60, 0.25, -0.15,
            "Recurring revenue and cash generation support owning the shares."),
    Planted(date(2026, 9, 15), TradeAction.ADD, 0.07, 0.65, 0.25, -0.15,
            "The quarter kept subscription revenue growing, so the position grows with it."),
    Planted(date(2026, 10, 1), TradeAction.TRIM, 0.04, 0.55, 0.20, -0.20,
            "Competition from newer tools makes a smaller position the better balance."),
    Planted(date(2026, 10, 15), TradeAction.ADD, 0.06, 0.62, 0.25, -0.15,
            "The shares fell further than the filings explain, so the position grows again."),
    Planted(date(2026, 11, 2), TradeAction.SELL, 0.0, 0.58, 0.20, -0.20,
            "The case for owning rests on growth the latest filings no longer show."),
)  # fmt: skip
"""Stand-ins chosen here, labelled planted: none is a model's answer or the fund's record."""

SUITE_LESSONS = load_agents().lessons.model_copy(
    update={
        "every_days": 7, "matured_horizon_days": 30, "min_decisions": 3, "max_proposed": 3,
        "expiry_days": 90, "max_active": 10, "max_tokens": 1000,
    }
)  # fmt: skip
"""The suite's own settings, the brief's starting values, so the recording doesn't move with
config/agents.yaml (a test checks config holds the same values)."""


@dataclass
class _Planted:
    """Plays the planted debates' answers in order. No model is asked, nothing is recorded."""

    answers: list[str]

    def send(self, request: Request) -> RawResponse:
        return RawResponse(
            model=request["model"], text=self.answers.pop(0), stop_reason="end_turn",
            usage=Usage(0, 0),
        )  # fmt: skip


def planted_answers(ticker: str, claim: str, p: Planted) -> list[str]:
    stop = {"kind": "stop_loss", "threshold": STOP_LOSS}
    analyst = {
        "ticker": ticker,
        "whats_new": NOTE,
        "thesis": f"{NOTE} {p.thesis}",
        "variant_view": f"{NOTE} The filings say more than the price does.",
        "valuation": f"{NOTE} The price asks for little growth.",
        "case_against": f"{NOTE} Newer tools could take share from the creative products.",
        "action": p.action.value,
        "size": p.size,
        "cited_claims": [claim],
        "p_thesis": p.p_thesis,
        "upside": p.upside,
        "downside": p.downside,
        "exit_triggers": [stop],
        "kill_criteria": [
            {"exit_trigger": "stop_loss", "filing_condition": None},
            {
                "exit_trigger": None,
                "filing_condition": "Adobe lowers its revenue target for the fiscal year.",
            },
        ],
        "key_unknowns": [
            {
                "question": "Does subscription revenue keep growing at its recent rate?",
                "resolved_by": "The next quarterly results.",
            }
        ],
        "review_horizon_days": 90,
        "conviction": p.p_thesis,
    }
    risk: dict[str, Any] = {"concerns": [], "max_size": p.size, "reasons": NOTE}
    pm = {"outcome": "approve", "size": p.size, "exit_triggers": [stop], "reasons": NOTE}
    return [
        json.dumps(room_answer(AgentRole.ANALYST, analyst)),
        json.dumps(room_answer(AgentRole.RISK, risk)),
        json.dumps(room_answer(AgentRole.PM, pm)),
    ]


@dataclass
class ReflectionWorld:
    world: LiveWorld
    user_db: UserDatabase
    fund_id: str
    config: AgentsConfig
    gateway: Gateway  # answers the reflection; its metering is this world's database
    rec: Recorder = WALL


@contextmanager
def reflection_world(
    gateway: Gateway,
    folder: Path,
    *,
    decisions: tuple[Planted, ...] = DECISIONS,
    world: LiveWorld | None = None,
    rec: Recorder | None = None,
) -> Generator[ReflectionWorld]:
    """The frozen world in `folder`, with the planted decisions made, filled and reviewed through
    the world's last session. `gateway` answers the reflection (metering moves here). Ids and
    stamps are deterministic unless `rec` says otherwise: the decision ids are in the
    reflection's inputs, so every run must send the same request to replay its recording."""
    rec = rec or deterministic_recorder(STAMP)
    w = world or load_world()
    prices = w.prices()
    user_db = UserDatabase(folder / "user.sqlite")
    owner = user_db.ensure().id
    first = decisions[0].decided
    with closing(user_db.connect()) as con:
        save_report(con, owner, w.report, w.digest, w.narrative)
        fund = funds.start(con, owner, inception=first, capital=w.starting_capital,
                           name=w.fund_name, rec=rec)  # fmt: skip
        engine.advance(con, owner, fund.id, prices, first, rec=rec)
    local = agents_suite._local_gateway(gateway, user_db)  # pyright: ignore[reportPrivateUsage]
    claim = next(iter(ins.claims_view(w.digest)))
    clock = ReplayClock(prices.calendar, first)
    answers: list[str] = []
    for p in decisions:
        answers += planted_answers(w.ticker, claim, p)
    room = Room(
        user_db=user_db,
        prices=prices,
        gateway=Gateway(local.cfg, _Planted(answers), user_db, cache=None, clock=local.clock),
        clock=clock,
        tickers=lambda t: t in w.known_tickers,
        run_id="planted-reflection",
        rec=rec,
    )
    for p in decisions:
        clock.set(p.decided)
        with closing(user_db.connect()) as con:
            engine.advance(con, owner, fund.id, prices, p.decided, rec=rec)
        request = ProposalRequest(ticker=w.ticker, action=p.action, report_id=w.report.id)
        done = run_debate(room, open_debate(room, request).proposal.id)
        if done.status is not DebateStatus.AWAITING_DECISION:
            raise RuntimeError(f"the planted {p.action.value} stopped at {done.status.value}")
        decide(room, done.proposal.id, DecisionOutcome.APPROVE, actor=PLANTED_BY)
    clock.set(w.session)
    with closing(user_db.connect()) as con:
        engine.advance(con, owner, fund.id, prices, w.session, rec=rec)
    config = load_agents().model_copy(update={"lessons": SUITE_LESSONS})
    yield ReflectionWorld(w, user_db, fund.id, config, local, rec)


def reflect(
    rw: ReflectionWorld, run_id: str, *, mode: ReflectionMode = ReflectionMode.LIVE
) -> reflection.Outcome:
    return reflection.reflect(
        user_db=rw.user_db, gateway=rw.gateway, config=rw.config, fund_id=rw.fund_id,
        session=rw.world.session, build_id=rw.world.prices().build_id, mode=mode, run_id=run_id,
        rec=rw.rec,
    )  # fmt: skip


def run(gateway: Gateway, run_id: str) -> list[Completion[Any]]:
    """The reflection, live: every model call the replay tests make."""
    completions: list[Completion[Any]] = []
    with tempfile.TemporaryDirectory() as tmp, reflection_world(gateway, Path(tmp)) as rw:
        out = reflect(rw, run_id)
        if out.completion is not None:
            completions.append(out.completion)
        copy_run_calls(rw.user_db, gateway.user_db, run_id)
    return completions
